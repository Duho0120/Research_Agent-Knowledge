import json
from decimal import Decimal
from types import SimpleNamespace
import pytest
from research_knowledge.analysis import analyze, OpenAIProvider
from research_knowledge.approval import create_request, ApprovalRequired
from research_knowledge.store import Store
from research_knowledge.telemetry import normalize_usage, estimate_cost, usage_report, report_markdown
from test_analysis import Provider


def usage(**overrides):
    value={"input_tokens":1000,"output_tokens":200,"total_tokens":1200,
           "input_tokens_details":{"cached_tokens":400,"cache_write_tokens":0},
           "output_tokens_details":{"reasoning_tokens":100}}
    value.update(overrides)
    return value


class MeteredProvider(Provider):
    def analyze(self,context,selected,image_paths):
        output,_=super().analyze(context,selected,image_paths)
        self.last_metadata={"response_model":"gpt-5.5-2026-04-23","response_id":"resp_fixture",
                            "provider_request_id":"req_fixture","service_tier":"default","response_status":"completed"}
        self.last_usage=usage()
        return output,self.last_usage


def test_cost_subsets_are_not_double_counted():
    result=estimate_cost(normalize_usage(usage()),"gpt-5.5",service_tier="default")
    assert Decimal(result["estimated_usd"])==Decimal("0.0092")
    assert result["calculation"]["uncached_input_tokens"]==600
    assert result["calculation"]["output_tokens_including_reasoning"]==200
    assert not result["billing_verified"]


def test_long_context_multiplier():
    r=estimate_cost(normalize_usage(usage(input_tokens=300000)),"gpt-5.5",service_tier="default")
    assert r["calculation"]["input_multiplier"]=="2" and r["calculation"]["output_multiplier"]=="1.5"


@pytest.mark.parametrize("raw,model,tier",[
    ({},"gpt-5.5","default"),(usage(),"unknown","default"),(usage(),"gpt-5.5","priority"),
    (usage(input_tokens=10),"gpt-5.5","default"),
    (usage(input_tokens_details={"cached_tokens":0,"cache_write_tokens":30}),"gpt-5.5","default"),
    (usage(output_tokens_details={"reasoning_tokens":999}),"gpt-5.5","default"),
])
def test_unknown_or_unsupported_billing_is_not_zero(raw,model,tier):
    assert estimate_cost(normalize_usage(raw),model,service_tier=tier)["estimated_usd"] is None


def test_success_reopen_and_cache_dont_duplicate_usage(store,seeded,context):
    p,e,r=seeded;provider=MeteredProvider()
    a=analyze(store,p["id"],r["id"],context,provider=provider,use_external=True)
    assert a["status"]=="analyzed_unverified"
    analyze(store,p["id"],r["id"],context,provider=provider,use_external=True)
    report=usage_report(Store(store.root),request_id=r["id"])
    assert report["provider_calls"]==1 and report["local_cache_hits"]==1
    assert report["tokens"]["input_tokens"]==1000
    assert report["cost"]["estimated_usd"]=="0.0092"
    assert report["calls"][0]["response_id"]=="resp_fixture"
    assert report["calls"][0]["duration_seconds"]>=0
    assert "0.0092" in report_markdown(report)


def test_timeout_leaves_durable_unknown_usage(store,seeded,context):
    p,e,r=seeded
    class InspectingProvider:
        def analyze(self,*args):
            pending=Store(store.root).all("usage")
            assert len(pending)==1 and pending[0]["status"]=="started"
            raise TimeoutError("secret-content-must-not-be-logged")
    a=analyze(store,p["id"],r["id"],context,provider=InspectingProvider(),use_external=True)
    report=usage_report(store)
    assert a["status"]=="failed" and report["calls"][0]["status"]=="provider_failed"
    assert report["tokens"]["input_tokens"] is None and report["cost"]["estimated_usd"] is None
    assert report["cost"]["unknown_cost_calls"]==1
    assert "secret-content" not in json.dumps(store.all("usage"))
    assert report["calls"][0]["error_type"]=="TimeoutError"


def test_invalid_semantics_or_quote_still_billed(store,seeded,context):
    p,e,r=seeded
    a=analyze(store,p["id"],r["id"],context,provider=MeteredProvider(bad=True),use_external=True)
    report=usage_report(store)
    assert a["status"]=="failed" and not store.all("hypothesis")
    assert report["calls"][0]["status"]=="invalid_output" and report["cost"]["estimated_usd"]=="0.0092"


def test_malformed_provider_json_keeps_usage(store,seeded,context):
    p,e,r=seeded
    provider=OpenAIProvider.__new__(OpenAIProvider);provider.model="gpt-5.5"
    response=SimpleNamespace(output_text="broken JSON",usage=SimpleNamespace(model_dump=lambda:usage()),
                             id="resp_bad",model="gpt-5.5",status="completed",service_tier="default",_request_id="req_bad")
    provider.client=SimpleNamespace(responses=SimpleNamespace(create=lambda **kwargs:response))
    a=analyze(store,p["id"],r["id"],context,provider=provider,use_external=True)
    assert a["status"]=="failed" and a["provider_usage"]["input_tokens"]==1000
    report=usage_report(store)
    assert report["calls"][0]["status"]=="invalid_output" and report["cost"]["estimated_usd"]=="0.0092"


def test_call_limit_creates_no_phantom_ledger(store,seeded,context):
    p,e,r=seeded
    for _ in range(2):
        analyze(store,p["id"],r["id"],context,provider=Provider(fail=True),use_external=True)
    with pytest.raises(ApprovalRequired):
        analyze(store,p["id"],r["id"],context,provider=Provider(),use_external=True)
    assert len(store.all("usage"))==2


def test_reports_scoped_and_history_not_fabricated(store,seeded,context):
    p,e,r=seeded
    store.put("analysis",{"id":"A-old","request_id":r["id"],"paper_id":p["id"],"experiment_id":context["experiment_id"],"status":"analyzed_unverified"})
    report=usage_report(store,request_id=r["id"])
    assert report["cost"]["untracked_legacy_analyses"]==1 and report["tokens"]["input_tokens"] is None
    assert usage_report(store,request_id="other")["cost"]["untracked_legacy_analyses"]==0


def test_interrupt_preserves_ledger(store,seeded,context):
    p,e,r=seeded
    class Interrupted:
        def analyze(self,*args):raise KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        analyze(store,p["id"],r["id"],context,provider=Interrupted(),use_external=True)
    assert store.all("usage")[0]["status"]=="interrupted"
    assert usage_report(store)["cost"]["estimated_usd"] is None


def test_cli_usage_markdown_and_export(store,seeded,context,tmp_path,capsys):
    from research_knowledge.cli import main
    from research_knowledge.wiki import export_wiki
    p,e,r=seeded
    analyze(store,p["id"],r["id"],context,provider=MeteredProvider(),use_external=True)
    path=tmp_path/"report.md"
    assert main(["--data",str(store.root),"usage","--request",r["id"],"--format","markdown","--output",str(path)])==0
    assert "0.0092" in path.read_text(encoding="utf-8")
    export_wiki(store,tmp_path/"vault")
    assert "0.0092" in (tmp_path/"vault"/"usage.md").read_text(encoding="utf-8")

def test_grouped_usage_matches_total(store,seeded,context):
    p,e,r=seeded
    analyze(store,p["id"],r["id"],context,provider=MeteredProvider(),use_external=True)
    report=usage_report(store)
    assert report["by_paper"][p["id"]]["tokens"]["input_tokens"]==report["tokens"]["input_tokens"]
    assert report["by_request"][r["id"]]["estimated_usd"]==report["cost"]["estimated_usd"]


def test_inflight_call_stays_unknown_after_restart(store,seeded,context):
    from research_knowledge.telemetry import new_call
    from research_knowledge.approval import reserve_call
    p,e,r=seeded
    call=new_call(request_id=r["id"],paper_id=p["id"],experiment_id=context["experiment_id"],analysis_id="A-interrupted",model="gpt-5.5",images=0,attempt=1)
    reserve_call(store,r["id"],paper_sha=p["sha256"],call_record=call)
    report=usage_report(Store(store.root))
    assert report["provider_duration_seconds"] is None and report["cost"]["estimated_usd"] is None
    assert report["calls"][0]["status"]=="started"


def test_explicit_visual_scope_and_provenance(store,seeded,context):
    p,e,r=seeded
    image=store.root/"image.png";image.write_bytes(b"fixture-image")
    visual=dict(e,id="E-visual",kind="figure",asset="image.png")
    store.put("evidence",visual)
    a=analyze(store,p["id"],r["id"],context,provider=MeteredProvider(),use_external=True,visual_evidence_ids=[visual["id"]])
    assert visual["id"] in a["selected_evidence_ids"] and store.all("usage")[0]["image_count"]==1


@pytest.mark.parametrize("ids",[["E-visual","E-visual"],["E-other"]])
def test_visual_scope_rejected_before_provider(store,seeded,context,ids):
    p,e,r=seeded
    other=dict(e,id="E-other",paper_id="P-other",asset="image.png")
    store.put("evidence",other)
    provider=MeteredProvider()
    with pytest.raises(ValueError):
        analyze(store,p["id"],r["id"],context,provider=provider,use_external=True,visual_evidence_ids=ids)
    assert provider.calls==0 and store.all("usage")==[]
