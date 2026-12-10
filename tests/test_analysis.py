import pytest
from research_knowledge.analysis import analyze, validate_output, add_user_hypothesis, record_result
from research_knowledge.approval import ApprovalRequired
from research_knowledge.store import Store


class Provider:
    def __init__(self,bad=False,fail=False):self.calls=0;self.bad=bad;self.fail=fail
    def analyze(self,context,selected,image_paths):
        self.calls+=1
        if self.fail:raise TimeoutError("fixture")
        e=selected[0]
        return {"claims":[{"text":"Test interpretation, not measured quality","evidence_id":e["id"],"quote":"Invented quotation rejected" if self.bad else e["text"][:50]}],
                "hypotheses":[{"title":"Controlled change","change":"One feature","conditions":"Same split; paper transfer unverified","test":"Compare fixed seeds","reject_if":"No improvement beyond noise","evidence_ids":[e["id"]]}],
                "limitations":["Fixture provider, not a real model"],"visual_observations":[]},{"input_tokens":100,"output_tokens":80}


def test_offline_never_calls_model(store,seeded,context):
    p,e,r=seeded;provider=Provider()
    result=analyze(store,p["id"],r["id"],context,provider=provider)
    assert result["status"]=="not_analyzed" and result["hypotheses"]==[] and provider.calls==0


def test_cited_output_cache_and_usage(store,seeded,context):
    p,e,r=seeded;provider=Provider()
    a=analyze(store,p["id"],r["id"],context,provider=provider,use_external=True)
    assert a["status"]=="analyzed_unverified" and len(a["hypotheses"])==1
    assert a["claims"][0]["verification"]=="quote_present_semantics_unverified"
    assert analyze(store,p["id"],r["id"],context,provider=provider,use_external=True)["cached"]
    assert provider.calls==1 and store.get("request",r["id"])["usage"]["calls"]==1
    assert Store(store.root).get("analysis",a["id"])["provider_usage"]["input_tokens"]==100


@pytest.mark.parametrize("bad,fail",[(True,False),(False,True)])
def test_invalid_or_failed_model_creates_no_hypothesis(store,seeded,context,bad,fail):
    p,e,r=seeded
    a=analyze(store,p["id"],r["id"],context,provider=Provider(bad,fail),use_external=True)
    assert a["status"]=="failed" and not store.all("hypothesis")
    assert store.get("request",r["id"])["usage"]["calls"]==1


def test_changed_question_rejected(store,seeded,context):
    p,e,r=seeded;context["question"]="Expanded scope"
    with pytest.raises(ValueError):analyze(store,p["id"],r["id"],context)


def test_unknown_citation_rejected():
    with pytest.raises(ValueError):validate_output({"claims":[{"text":"claim","evidence_id":"unknown","quote":"long enough quote"}],"hypotheses":[]},[])


def test_empty_quote_rejected(seeded):
    p,e,r=seeded
    with pytest.raises(ValueError):validate_output({"claims":[{"text":"claim","evidence_id":e["id"],"quote":""}],"hypotheses":[]},[e])


def test_visual_claim_requires_attached_image(seeded):
    p,e,r=seeded
    with pytest.raises(ValueError):validate_output({"claims":[],"hypotheses":[],"visual_observations":[{"evidence_id":e["id"]}]},[e])


def test_local_outcomes_and_contradictions_preserved(store,seeded,context):
    p,e,r=seeded
    h=add_user_hypothesis(store,paper_id=p["id"],context=context,title="User idea",change="One change",evidence_ids=[e["id"]],conditions="Fixed split",test="Compare",reject_if="No gain")
    assert h["origin"]=="user_provided_not_model_generated"
    x=record_result(store,h["id"],experiment_id="trial-a",outcome="observed_improvement",metrics={"baseline":.8,"candidate":.82},note="Synthetic unit test, not real performance")
    record_result(store,h["id"],experiment_id="trial-b",outcome="no_improvement",metrics={"baseline":.8,"candidate":.79},note="Different condition, synthetic")
    latest=store.get("hypothesis",h["id"])
    assert len(latest["result_ids"])==2 and latest["status"]=="no_improvement"
    assert store.get("result",x["id"])["outcome"]=="observed_improvement"


def test_retrieval_is_paper_scoped(store,seeded):
    assert store.search("accuracy",paper_id="other")==[]


def test_search_injection_is_data(store,seeded):
    store.search('accuracy" OR 1=1; DROP TABLE records; --')
    assert len(store.all("paper"))==1


def test_sdk_image_adapter_payload_and_usage(tmp_path):
    from types import SimpleNamespace
    from research_knowledge.analysis import OpenAIProvider
    captured={}
    class Responses:
        def create(self,**kwargs):
            captured.update(kwargs)
            return SimpleNamespace(output_text='{"claims":[],"hypotheses":[]}',usage=SimpleNamespace(model_dump=lambda:{"input_tokens":42}))
    provider=OpenAIProvider.__new__(OpenAIProvider)
    provider.client=SimpleNamespace(responses=Responses());provider.model="explicit-test-model"
    image=tmp_path/"crop.png";image.write_bytes(b"fixture-image-bytes")
    output,usage=provider.analyze({"question":"q"},[{"id":"E-img"}],[("E-img",image)])
    assert captured["model"]=="explicit-test-model" and captured["store"] is False
    assert captured["max_output_tokens"]==12000
    parts=captured["input"][0]["content"]
    assert parts[-1]["type"]=="input_image" and parts[-1]["image_url"].startswith("data:image/png;base64,")
    assert "E-img" in parts[-2]["text"] and usage["input_tokens"]==42
    assert output=={"claims":[],"hypotheses":[]}


def test_missing_api_key_is_not_a_model_analysis(store,seeded,context,monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY",raising=False)
    p,e,r=seeded
    with pytest.raises(ValueError,match="OPENAI_API_KEY"):
        analyze(store,p["id"],r["id"],context,use_external=True)
    assert not store.all("hypothesis")
    assert store.get("request",r["id"])["usage"]["calls"]==0
