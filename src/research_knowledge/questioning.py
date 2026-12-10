"""Stage 1: traceable question drafts from structured experiment snapshots.

No domain keyword classifier, retrieval, provider, or experiment execution.
Gap types and unknowns are supplied by the caller, not inferred from raw logs.
"""
from copy import deepcopy
from .store import uid, now
from .insights import signature, require_text

GAP_TYPES = {"knowledge", "empirical", "state"}


def _strings(value, name):
    if not isinstance(value, list) or any(not isinstance(x, str) or not x.strip() for x in value):
        raise ValueError(name + " must be a list of nonempty strings")


def validate_snapshot(snapshot):
    if not isinstance(snapshot, dict):
        raise ValueError("Experiment snapshot must be an object")
    s = deepcopy(snapshot)
    require_text(s, ("project_id", "experiment_id", "round_id", "objective", "current_axis", "success_criterion", "provenance"))
    _strings(s.get("constraints"), "constraints")
    for collection in ("observations", "gaps"):
        if not isinstance(s.get(collection), list):
            raise ValueError(collection + " must be explicit, even when empty")
        ids = set()
        for item in s[collection]:
            if not isinstance(item, dict):
                raise ValueError(collection + " items must be objects")
            require_text(item, ("id",))
            if item["id"] in ids:
                raise ValueError("Duplicate " + collection + " id")
            ids.add(item["id"])
    observations = {o["id"]: o for o in s["observations"]}
    for o in observations.values():
        require_text(o, ("statement", "source_ref", "status"))
        if o["status"] not in {"reported", "hypothesis"}:
            raise ValueError("Observations are reported inputs or hypotheses, never automatically verified")
    for g in s["gaps"]:
        require_text(g, ("kind", "unknown", "decision", "why_now"))
        if g["kind"] not in GAP_TYPES:
            raise ValueError("Gap kind must be knowledge, empirical or state")
        _strings(g.get("observation_ids"), "observation_ids")
        _strings(g.get("alternatives"), "alternatives")
        _strings(g.get("required_context"), "required_context")
        if len(set(g["observation_ids"])) != len(g["observation_ids"]):
            raise ValueError("Duplicate observation reference")
        if any(x not in observations for x in g["observation_ids"]):
            raise ValueError("Unknown observation reference")
    return s


def prepare_questions(store, snapshot):
    s = validate_snapshot(snapshot)
    if s.get('axis_scope_id'):
        from .axis_scope import checked
        axis=checked(store,s['axis_scope_id'],project_id=s['project_id'],experiment_id=s['experiment_id'])
        if s['current_axis'] not in {axis['spec']['current_axis']['id'],axis['spec']['current_axis']['label']}:
            raise ValueError('Question draft names a different current axis')
    observations = {o["id"]: o for o in s["observations"]}
    questions = []
    for g in s["gaps"]:
        refs = [deepcopy(observations[x]) for x in g["observation_ids"]]
        missing = g["required_context"]
        conditional = not refs or any(o["status"] == "hypothesis" for o in refs)
        if g["kind"] == "knowledge":
            inquiry = "관련 방법·적용 조건·실패 조건에 관해 어떤 근거가 있으며, 우리 조건에서 무엇을 확인해야 하는가?"
            route = "knowledge_question_candidate"
        elif g["kind"] == "empirical":
            inquiry = "현재 데이터와 평가 조건에서 어떤 통제 비교와 측정으로 이 불확실성을 판단할 수 있는가?"
            route = "local_comparison_question"
        else:
            inquiry = "판단 전에 어떤 현재 상태와 기록을 확인해야 하는가?"
            route = "state_confirmation_question"
        question = (f"현재 개선축: {s['current_axis']}. 이번 목표: {s['objective']}. 판단 기준: {s['success_criterion']}. "
                    f"판단할 사항: {g['decision']}. 확인할 내용: {g['unknown']}. {inquiry}")
        questions.append({
            "id": "Q-" + g["id"], "gap_id": g["id"], "kind": g["kind"],
            "question": question, "decision": g["decision"], "unknown": g["unknown"],
            "why_now": g["why_now"], "observation_refs": refs,
            "premise": "conditional_unverified" if conditional else "reported_not_independently_verified",
            "alternatives": g["alternatives"], "required_context": missing,
            "status": "needs_context" if missing else "draft_for_review",
            "route_hint": "clarify_context_first" if missing else route,
            "current_axis": s["current_axis"], "axis_action": "undecided",
            "constraints": s["constraints"], "answer_is_not_assumed": True,
        })
    return store.put("experiment_questions", {
        "id": uid("EQ"), "created_at": now(), "schema_version": 1,
        "project_id": s["project_id"], "round_id": s["round_id"], "experiment_id": s["experiment_id"],
        "snapshot": s, "snapshot_sha256": signature(s), "questions": questions,
        "status": "draft_for_review" if questions else "no_question_identified_from_supplied_gaps",
        "method": "structured_gap_to_question_rules_not_llm_log_understanding",
        "input_verification": "caller_supplied_not_independently_verified",
        "next_step_executed": False, "provider_calls": 0, "external_search_performed": False,
        "execution_authority": False, "axis_change_authorized": False,
    })


def check_questions(store, record_id, snapshot):
    record = store.get("experiment_questions", record_id)
    if signature(validate_snapshot(snapshot)) != record["snapshot_sha256"]:
        raise ValueError("Experiment context changed; draft questions again")
    if record['snapshot'].get('axis_scope_id'):
        from .axis_scope import checked
        checked(store,record['snapshot']['axis_scope_id'],project_id=record['project_id'],experiment_id=record['experiment_id'])
    return record


def questions_markdown(record):
    s = record["snapshot"]
    lines = [f"# 질문 초안: {s['experiment_id']} / {s['round_id']}", "",
             f"목표: {s['objective']}", f"판단 기준: {s['success_criterion']}",
             f"기존 개선축: {s['current_axis']}", f"입력 출처: {s['provenance']}", "",
             "입력 기록을 정리한 검토용 초안입니다. 원인·효과를 확정하거나 다음 단계를 실행하지 않습니다.", ""]
    if not record["questions"]:
        lines += ["제공된 불확실성이 없어 질문을 생성하지 않았습니다. 실험에 문제가 없다는 판정은 아닙니다.", ""]
    labels = {"knowledge": "지식 확인", "empirical": "직접 비교", "state": "상태 확인"}
    for q in record["questions"]:
        lines += [f"## {q['id']} · {labels[q['kind']]}", "", q["question"], "",
                  f"지금 묻는 이유: {q['why_now']}", "관찰/가정:"]
        lines += [f"- [{o['status']}] {o['statement']} (입력 출처: {o['source_ref']})" for o in q["observation_refs"]] or ["- 관찰 근거가 없어 조건부 질문입니다."]
        lines += ["", "대안: " + (" / ".join(q["alternatives"]) or "미정 — 특정 해법을 전제하지 않음"),
                  "먼저 확인할 정보: " + (" / ".join(q["required_context"]) or "입력에 명시된 누락 없음; 충분성은 미검증"),
                  "제약: " + (" / ".join(q["constraints"]) or "입력에 명시된 제약 없음"),
                  "기존 개선축 변경: 미결정", ""]
    return "\n".join(lines)
