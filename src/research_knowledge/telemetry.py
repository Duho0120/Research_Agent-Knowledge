"""Durable call accounting. Unknown billing is never represented as free."""
from __future__ import annotations
from contextlib import contextmanager
from decimal import Decimal
from time import perf_counter
from .store import now, uid

RATE = {
    "id": "openai-gpt-5.5-standard-2026-10-27",
    "models": ["gpt-5.5", "gpt-5.5-2026-04-23"],
    "input_per_million": "5", "cached_input_per_million": "0.50",
    "output_per_million": "30", "currency": "USD", "checked_on": "2026-10-27",
    "source": "https://developers.openai.com/api/docs/models/gpt-5.5",
    "assumptions": "Standard public API, no regional uplift, no tools; not an invoice",
}
SOL_RATE = {
    **RATE, "id": "openai-gpt-6.1-sol-standard-2026-11-16", "models": ["gpt-6.1-sol"],
    "input_per_million": "2", "cached_input_per_million": "0.10", "cache_write_per_million": "2.50",
    "output_per_million": "10", "checked_on": "2026-11-16",
    "source": "https://developers.openai.com/api/docs/models/gpt-6.1-sol",
}
TOKEN_FIELDS = ("input_tokens", "output_tokens", "cached_tokens", "reasoning_tokens", "total_tokens", "cache_write_tokens")


def count(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def normalize_usage(raw):
    raw = raw if isinstance(raw, dict) else {}
    inputs, outputs = raw.get("input_tokens_details") or {}, raw.get("output_tokens_details") or {}
    return {"input_tokens": count(raw.get("input_tokens")), "output_tokens": count(raw.get("output_tokens")),
            "total_tokens": count(raw.get("total_tokens")), "cached_tokens": count(inputs.get("cached_tokens")),
            "cache_write_tokens": count(inputs.get("cache_write_tokens")), "reasoning_tokens": count(outputs.get("reasoning_tokens"))}


def estimate_cost(tokens, model, *, service_tier=None, provider="openai"):
    base = {"status": "unknown", "estimated_usd": None, "currency": "USD", "billing_verified": False}
    rate = next((item for item in (RATE, SOL_RATE) if model in item["models"]), None)
    if provider != "openai" or rate is None:
        return dict(base, reason="No verified price for actual response model")
    if service_tier != "default":
        return dict(base, reason="Only standard/default service tier is priced")
    i, o, c = (tokens.get(k) for k in ("input_tokens", "output_tokens", "cached_tokens"))
    if any(x is None for x in (i, o, c)):
        return dict(base, reason="Required usage fields were not reported")
    if c > i or (tokens.get("reasoning_tokens") or 0) > o:
        return dict(base, reason="Inconsistent usage counts")
    written = tokens.get("cache_write_tokens") or 0
    if written and ("cache_write_per_million" not in rate or c + written > i):
        return dict(base, reason="Cache-write pricing is unknown or usage counts are inconsistent")
    input_multiplier = Decimal(2 if i > 272000 else 1)
    output_multiplier = Decimal("1.5" if i > 272000 else "1")
    value = ((Decimal(i-c-written)*Decimal(rate["input_per_million"]) + Decimal(c)*Decimal(rate["cached_input_per_million"])
              + Decimal(written)*Decimal(rate.get("cache_write_per_million", "0"))) * input_multiplier
             + Decimal(o)*Decimal(rate["output_per_million"])*output_multiplier) / Decimal(1000000)
    # Cached tokens are a subset of input. Reasoning is a subset of output.
    return dict(base, status="estimated", estimated_usd=str(value), price_snapshot=dict(rate),
                calculation={"uncached_input_tokens": i-c-written, "cached_input_tokens": c, "output_tokens_including_reasoning": o,
                             "input_multiplier": str(input_multiplier), "output_multiplier": str(output_multiplier)})


def new_call(*, request_id, paper_id, experiment_id, analysis_id, model, images, attempt):
    return {"id": uid("U"), "kind": "provider_call", "provider": "openai", "stage": "paper_analysis",
            "request_id": request_id, "paper_id": paper_id, "experiment_id": experiment_id, "analysis_id": analysis_id,
            "requested_model": model, "response_model": None, "response_id": None, "provider_request_id": None,
            "service_tier": None, "image_count": images, "attempt": attempt, "retry_of": None, "sdk_retries": 0,
            "started_at": now(), "finished_at": None, "duration_seconds": None, "status": "started",
            "usage": normalize_usage({}), "cost": {"status": "unknown", "estimated_usd": None, "billing_verified": False}}


def finish_call(store, record, *, started, status, raw_usage, metadata, error_type=None):
    record.update(finished_at=now(), duration_seconds=round(perf_counter()-started, 6), status=status,
                  usage=normalize_usage(raw_usage), error_type=error_type)
    # Deliberate allowlist: no HTTP headers, prompts, exception messages or keys.
    for field in ("response_model", "response_id", "provider_request_id", "service_tier", "response_status"):
        value = metadata.get(field)
        record[field] = value if isinstance(value, str) else record.get(field)
    progress = metadata.get("transport_progress")
    if isinstance(progress, dict):
        from .transport import safe_progress
        record["transport_progress"] = safe_progress(progress)
    record["cost"] = estimate_cost(record["usage"], record["response_model"], service_tier=record["service_tier"])
    return store.put("usage", record)


def cache_event(store, *, request_id, paper_id, experiment_id, source_analysis_id):
    return store.put("usage", {"id": uid("U"), "kind": "local_cache_hit", "stage": "paper_analysis",
        "request_id": request_id, "paper_id": paper_id, "experiment_id": experiment_id,
        "source_analysis_id": source_analysis_id, "created_at": now(), "status": "cache_hit",
        "usage": {k: 0 for k in TOKEN_FIELDS}, "cost": {"status": "no_provider_call", "estimated_usd": "0", "billing_verified": False}})


@contextmanager
def measured_stage(store, stage, **links):
    record = {"id": uid("S"), "stage": stage, "started_at": now(), "status": "started", **links}
    store.put("stage", record)
    start = perf_counter()
    try:
        yield record
        if record["status"] == "started":
            record["status"] = "completed"
    except BaseException as exc:
        record.update(status="failed", error_type=type(exc).__name__)
        raise
    finally:
        record.update(finished_at=now(), duration_seconds=round(perf_counter()-start, 6))
        store.put("stage", record)


def usage_report(store, *, request_id=None, paper_id=None, experiment_id=None):
    filters = {k:v for k,v in {"request_id": request_id, "paper_id": paper_id, "experiment_id": experiment_id}.items() if v}
    def matches(x):
        return all(x.get(k) == v for k,v in filters.items())
    events = sorted([e for e in store.all("usage") if matches(e)],key=lambda e:e.get("started_at",e.get("created_at","")))
    calls = [e for e in events if e["kind"] == "provider_call"]
    totals, known, missing = {}, {}, {}
    for field in TOKEN_FIELDS:
        vals = [e["usage"].get(field) for e in calls]
        missing[field] = sum(v is None for v in vals)
        known[field] = sum(v for v in vals if v is not None)
        totals[field] = known[field] if not missing[field] else None
    costs = [e["cost"].get("estimated_usd") for e in calls]
    unknown = sum(v is None for v in costs)
    subtotal = sum((Decimal(v) for v in costs if v is not None), Decimal(0))
    tracked = {e["analysis_id"] for e in calls}
    call_by_id = {e["id"]: e for e in calls}
    for derived in store.all("analysis"):
        source = call_by_id.get(derived.get("source_usage_id"))
        if (derived.get("origin") == "local_revalidation_of_recorded_output" and source
                and source["analysis_id"] == derived.get("source_analysis_id")
                and derived.get("experiment_id") == source.get("experiment_id")):
            tracked.add(derived["id"])
    legacy = [a for a in store.all("analysis") if matches(a) and a.get("status") != "not_analyzed"
              and a.get("status") != "insufficient_evidence" and a["id"] not in tracked]
    if legacy:
        totals = {field: None for field in TOKEN_FIELDS}
    stages = sorted([s for s in store.all("stage") if matches(s)],key=lambda s:s["started_at"])
    def groups(field):
        out={}
        for c in calls:
            key=c.get(field) or "unreported"
            out.setdefault(key,[]).append(c)
        summary={}
        for key,items in out.items():
            values=[c["cost"].get("estimated_usd") for c in items]
            subtotal=sum((Decimal(v) for v in values if v is not None),Decimal(0))
            unknowns=sum(v is None for v in values)
            summary[key]={"provider_calls":len(items),
                          "tokens":{f:None if any(c["usage"].get(f) is None for c in items) else sum(c["usage"][f] for c in items) for f in TOKEN_FIELDS},
                          "known_cost_subtotal_usd":str(subtotal), "unknown_cost_calls":unknowns,
                          "estimated_usd":None if unknowns else str(subtotal)}
        return summary
    return {"filters": filters, "provider_calls": len(calls), "local_cache_hits": sum(e["kind"]=="local_cache_hit" for e in events),
            "tokens": totals, "known_token_subtotals": known, "missing_usage_calls": missing,
            "cost": {"currency": "USD", "status": "incomplete" if unknown or legacy else "estimated",
                     "estimated_usd": str(subtotal) if not unknown and not legacy else None,
                     "known_subtotal_usd": str(subtotal), "unknown_cost_calls": unknown,
                     "untracked_legacy_analyses": len(legacy), "billing_verified": False},
            "provider_duration_seconds": None if any(e.get("duration_seconds") is None for e in calls) else round(sum(e["duration_seconds"] for e in calls), 6),
            "timing_note": "Client elapsed time, including network and host pauses; not server processing time. Stages may overlap. Historical web search/download and chat costs are not measured.",
            "external_services":[e for e in events if e["kind"]=="external_service"], "by_stage":groups("stage"), "by_paper":groups("paper_id"), "by_request":groups("request_id"),
            "by_experiment":groups("experiment_id"), "by_model":groups("response_model"),
            "calls": calls, "cache_events": [e for e in events if e["kind"] == "local_cache_hit"], "stages": stages}


def report_markdown(report):
    def fmt(v):
        return "집계되지 않음" if v is None else str(v)
    lines = ["# 논문 기능 사용량·비용", "", f"- 실제 API 호출: {report['provider_calls']}회",
             f"- 로컬 캐시 재사용: {report['local_cache_hits']}회 (새 API 호출 없음)",
             f"- 입력 토큰: {fmt(report['tokens']['input_tokens'])}", f"- 출력 토큰: {fmt(report['tokens']['output_tokens'])}",
             f"- 캐시 입력 토큰: {fmt(report['tokens']['cached_tokens'])} (입력에 포함)",
             f"- 추론 토큰: {fmt(report['tokens']['reasoning_tokens'])} (출력에 포함)",
             f"- 총 추정 비용: {fmt(report['cost']['estimated_usd'])} USD",
             f"- 확인 가능한 호출의 추정 비용 소계: {report['cost']['known_subtotal_usd']} USD",
             f"- 비용 미집계 호출: {report['cost']['unknown_cost_calls']}회",
             f"- 추적 도입 전 분석: {report['cost']['untracked_legacy_analyses']}건",
             f"- 호출 클라이언트 경과 시간 합계: {fmt(report['provider_duration_seconds'])}초", "",
             "비용은 저장한 공개 단가로 계산한 추정값이며 청구 확정액이 아닙니다. 이미지 토큰은 입력에 포함되며 별도 추산해 더하지 않습니다.",
             "과거 웹 탐색·다운로드·대화 비용은 소급 집계하지 않습니다. 미응답 호출의 사용량은 0으로 간주하지 않습니다.", "",
             "| 단계 | 상태 | 요청 모델 → 응답 모델 | 입력 / 출력 | 추정 USD | 소요 초 |", "|---|---|---|---|---|---|"]
    for c in report["calls"]:
        lines.append(f"| {c['stage']} | {c['status']} | {c['requested_model']} → {fmt(c.get('response_model'))} | {fmt(c['usage']['input_tokens'])} / {fmt(c['usage']['output_tokens'])} | {fmt(c['cost'].get('estimated_usd'))} | {fmt(c.get('duration_seconds'))} |")
    if not report["calls"]:
        lines.append("| 기록 없음 | — | — | — | — | — |")
    services=report.get("external_services",[])
    if services:
        lines += ["", "## 외부 메타데이터 검색", "", "추론 호출과 별도입니다. 공개 Crossref API에는 구독 자격 증명을 사용하지 않습니다.", ""]
        for event in services:
            lines += [f"- {event['provider']}: {event['status']}, {fmt(event.get('duration_seconds'))}초, 비용 처리: {event['cost']['status']}"]
    lines += ["", "## 로컬 처리 시간", "", "| 단계 | 상태 | 소요 초 |", "|---|---|---|"]
    for s in report["stages"]:
        lines.append(f"| {s['stage']} | {s['status']} | {fmt(s.get('duration_seconds'))} |")
    return "\n".join(lines)+"\n"
