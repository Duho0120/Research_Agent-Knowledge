"""Applicability proposals only. This module never writes original experiment state."""
from __future__ import annotations
from copy import deepcopy
from .store import digest, dump, now, uid
from .review import planning_hypotheses

DECISIONS = {"candidate", "revise", "hold", "reject"}
AXIS_ACTIONS = {"retain", "refine", "switch", "audit"}
REQUIRED_REVIEW = ("rationale", "conditions", "cost_and_complexity", "single_change", "comparison_condition_id", "test", "success_if", "reject_if", "return_condition")
STATE_FIELDS = ("active_axis", "best_trial", "base_trial", "base_code_sha256", "attempts", "axis_history", "user_insights")


def state_digest(state):
    if not isinstance(state, dict) or any(k not in state for k in STATE_FIELDS):
        raise ValueError("Snapshot requires active_axis, best/base trial, code hash, attempts, axis history and user insights")
    sha = state["base_code_sha256"]
    if not isinstance(sha, str) or len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha.lower()):
        raise ValueError("A full base code SHA256 is required")
    # Canonical hash does not depend on JSON key order.
    import json
    return digest(json.dumps(state, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())


def require_eligible(store, hypothesis_id):
    eligible = {h["id"]:h for h in planning_hypotheses(store)}
    if hypothesis_id not in eligible:
        raise ValueError("Source-reviewed hypothesis required before a plan can be a candidate")
    return eligible[hypothesis_id]


def propose_plan(store, hypothesis_id, *, state_snapshot, assessment, round_context_id=None):
    h = store.get("hypothesis", hypothesis_id)
    fingerprint = state_digest(state_snapshot)
    round_context=None
    if round_context_id:
        from .round_memory import validate_round_context
        round_context=store.get('round_context',round_context_id)
        if not validate_round_context(store,round_context_id)['sources_current']:
            raise ValueError('Retrieved context is stale; refresh before planning')
        if (round_context['project_id']!=state_snapshot.get('project_id')
                or round_context['round_id']!=state_snapshot.get('round_id')):
            raise ValueError('Retrieved project/round differs from the explicit planning snapshot')
    if not isinstance(assessment, dict):
        raise ValueError("Assessment must be an object")
    decision, action = assessment.get("decision"), assessment.get("axis_action")
    if decision not in DECISIONS or action not in AXIS_ACTIONS:
        raise ValueError("Invalid applicability decision or axis action")
    for field in REQUIRED_REVIEW:
        if not isinstance(assessment.get(field), str) or not assessment[field].strip():
            raise ValueError(f"Assessment requires {field}")
    alternatives = assessment.get("alternatives")
    if not isinstance(alternatives, dict) or any(not isinstance(alternatives.get(k), str) or not alternatives[k].strip() for k in ("keep_existing", "simpler_option", "no_change")):
        raise ValueError("Compare keeping the current method, a simpler option and no change")
    if not isinstance(assessment.get("user_direction_conflict"), bool):
        raise ValueError("Explicit user-direction conflict assessment required")
    target = assessment.get("target_axis")
    if action == "retain" and target != state_snapshot["active_axis"]:
        raise ValueError("Retain must preserve the existing axis")
    if action != "retain" and (not isinstance(target, str) or not target.strip()):
        raise ValueError("An axis proposal requires a target")
    if decision == "candidate":
        require_eligible(store, hypothesis_id)
    record = {"id":uid("PL"), "hypothesis_id":hypothesis_id, "paper_id":h["paper_id"], "experiment_id":h["experiment_id"],
              "created_at":now(), "state_snapshot":deepcopy(state_snapshot), "state_sha256":fingerprint,
              "assessment":deepcopy(assessment), "status":"pending_plan_review" if decision == "candidate" else decision,
              "origin":"explicit_assessment_not_automatic_llm_judgment", "execution_ready":False,
              "axis_transition": {"action":action, "previous":state_snapshot["active_axis"], "proposed":target,
                                  "status":"proposal_only", "apply_at":"next_experiment_boundary_after_adapter_validation"},
              "invariants":{"reset_attempts":False, "consume_user_insights":False, "replace_base_code":False,
                            "mark_previous_axis_failed":False, "modify_running_trial":False}}
    if round_context:
        record.update(round_context_id=round_context_id,target_round_id=round_context['round_id'],
                      retrieval_source_references=deepcopy(round_context['source_references']),
                      retrieved_context_authority='reference_only_not_approval')
    return store.put("plan", record)


def review_plan(store, plan_id, *, approve, note, current_state, direction_change_authorized=False):
    if not isinstance(note, str) or not note.strip():
        raise ValueError("A human plan-review rationale is required")
    plan = store.get("plan", plan_id)
    if plan["status"] != "pending_plan_review":
        raise ValueError("Only a pending candidate may be reviewed; revisions require a new proposal")
    if state_digest(current_state) != plan["state_sha256"]:
        raise ValueError("Experiment state changed; create a fresh proposal")
    if approve:
        if plan.get('round_context_id'):
            from .round_memory import validate_round_context
            if not validate_round_context(store,plan['round_context_id'])['sources_current']:
                raise ValueError('Retrieved context changed; refresh and re-propose before approval')
        insights=current_state.get("user_insights")
        if insights is None or (isinstance(insights,dict) and (insights.get("status") in {"unknown","not_in_snapshot"} or insights.get("execution_blocked_until_refreshed"))):
            raise ValueError("User insight state is unknown; refresh it before approving execution candidates")
        require_eligible(store, plan["hypothesis_id"])
        if plan["assessment"]["user_direction_conflict"] and not direction_change_authorized:
            raise ValueError("User direction change requires explicit human authorization")
    record = {"id":uid("PV"), "plan_id":plan_id, "decision":"approve" if approve else "reject", "note":note,
              "reviewer":"trusted_local_user", "direction_change_authorized":direction_change_authorized, "created_at":now()}
    plan.update(status="approved_proposal" if approve else "reject", review_id=record["id"])
    # Approval permits an isolated execution candidate, never original runtime mutation.
    with store.connect() as db:
        store.put_in(db, "plan_review", record)
        store.put_in(db, "plan", plan)
    return record


def ready_plans(store, *, current_state):
    fingerprint = state_digest(current_state)
    insights=current_state.get("user_insights")
    if insights is None or (isinstance(insights,dict) and (insights.get("status") in {"unknown","not_in_snapshot"} or insights.get("execution_blocked_until_refreshed"))):
        return []
    eligible = {h["id"] for h in planning_hypotheses(store)}
    from .round_memory import validate_round_context
    return [dict(p, isolated_execution_eligible=True) for p in store.all("plan")
            if p["status"] == "approved_proposal" and p["state_sha256"] == fingerprint and p["hypothesis_id"] in eligible
            and (not p.get('round_context_id') or validate_round_context(store,p['round_context_id'])['sources_current'])]
