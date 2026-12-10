from copy import deepcopy
import json
import pytest
from research_knowledge.analysis import analyze
from research_knowledge.planning import propose_plan, review_plan, ready_plans, state_digest
from research_knowledge.review import review_analysis
from research_knowledge.wiki import export_wiki
from test_analysis import Provider


@pytest.fixture
def state():
    return {"active_axis":"sample_weighting","best_trial":"trial032","base_trial":"trial032","base_code_sha256":"a"*64,
            "attempts":{"sample_weighting":4},"axis_history":[{"axis":"sample_weighting","status":"held"}],
            "user_insights":[{"id":"I-1","status":"pending","scope":"single_trial"}]}


@pytest.fixture
def assessment():
    return {"decision":"candidate","axis_action":"audit","target_axis":"validation_representativeness",
            "rationale":"Local and submission order differ; this does not establish causation",
            "conditions":"Paper assumptions may not transfer to exogenous features",
            "cost_and_complexity":"Two fixed candidates over several chronological folds",
            "single_change":"Validation boundaries only; fixed features, models and weighting candidates",
            "comparison_condition_id":"isolated-folds-v1","test":"Compare candidate ranking across folds",
            "success_if":"Rank stability and limitations are documented","reject_if":"Leakage or unrepresentative partitions",
            "return_condition":"Keep weighting history; return if audit does not support a change",
            "alternatives":{"keep_existing":"Continue weighting axis","simpler_option":"Inspect existing residuals","no_change":"Retain current result and hold"},
            "user_direction_conflict":False}


@pytest.fixture
def reviewed(store,seeded,context):
    p,e,r=seeded
    a=analyze(store,p["id"],r["id"],context,provider=Provider(),use_external=True)
    review_analysis(store,a["id"],claim_ids=["C-1"],hypothesis_ids=a["hypotheses"],approve=True,note="Synthetic source check",source_checked=True)
    return a


def test_unreviewed_candidate_is_blocked_but_rejection_is_recordable(store,seeded,context,state,assessment):
    p,e,r=seeded;a=analyze(store,p["id"],r["id"],context,provider=Provider(),use_external=True)
    with pytest.raises(ValueError,match="Source-reviewed"):
        propose_plan(store,a["hypotheses"][0],state_snapshot=state,assessment=assessment)
    assessment["decision"]="reject"
    plan=propose_plan(store,a["hypotheses"][0],state_snapshot=state,assessment=assessment)
    assert plan["status"]=="reject" and not plan["execution_ready"]


@pytest.mark.parametrize("decision",["candidate","revise","hold","reject"])
def test_proposals_never_mutate_axis_trials_attempts_or_insights(store,reviewed,state,assessment,decision):
    before=deepcopy(state);assessment["decision"]=decision
    plan=propose_plan(store,reviewed["hypotheses"][0],state_snapshot=state,assessment=assessment)
    assert state==before and plan["state_snapshot"]==before
    assert all(v is False for v in plan["invariants"].values())
    assert plan["axis_transition"]["status"]=="proposal_only"
    assert ready_plans(store,current_state=state)==[]
    state["attempts"]["sample_weighting"]=999
    assert store.get("plan",plan["id"])["state_snapshot"]==before


def test_separate_plan_review_and_stale_state_gate(store,reviewed,state,assessment):
    plan=propose_plan(store,reviewed["hypotheses"][0],state_snapshot=state,assessment=assessment)
    before=deepcopy(state)
    review_plan(store,plan["id"],approve=True,note="Allow this isolated proposal only",current_state=state)
    assert state==before
    assert len(ready_plans(store,current_state=state))==1
    state["attempts"]["sample_weighting"]+=1
    assert ready_plans(store,current_state=state)==[]
    assert store.get("plan",plan["id"])["execution_ready"] is False


def test_state_change_rejected_before_plan_review(store,reviewed,state,assessment):
    plan=propose_plan(store,reviewed["hypotheses"][0],state_snapshot=state,assessment=assessment)
    state["base_trial"]="different"
    with pytest.raises(ValueError,match="state changed"):
        review_plan(store,plan["id"],approve=True,note="stale",current_state=state)


def test_source_revocation_invalidates_approved_plan(store,reviewed,state,assessment):
    plan=propose_plan(store,reviewed["hypotheses"][0],state_snapshot=state,assessment=assessment)
    review_plan(store,plan["id"],approve=True,note="Synthetic approval",current_state=state)
    review_analysis(store,reviewed["id"],claim_ids=["C-1"],hypothesis_ids=[],approve=False,note="Support withdrawn",source_checked=True)
    assert ready_plans(store,current_state=state)==[]


def test_user_direction_conflict_needs_explicit_adjustment(store,reviewed,state,assessment):
    assessment["user_direction_conflict"]=True
    plan=propose_plan(store,reviewed["hypotheses"][0],state_snapshot=state,assessment=assessment)
    with pytest.raises(ValueError,match="direction change"):
        review_plan(store,plan["id"],approve=True,note="insufficient",current_state=state)
    review_plan(store,plan["id"],approve=True,note="Human explicitly allows this direction",current_state=state,direction_change_authorized=True)
    assert ready_plans(store,current_state=state)


def test_no_automatic_revival_or_repeated_review(store,reviewed,state,assessment):
    assessment["axis_action"]="retain";assessment["target_axis"]=state["active_axis"]
    plan=propose_plan(store,reviewed["hypotheses"][0],state_snapshot=state,assessment=assessment)
    review_plan(store,plan["id"],approve=False,note="Prefer no change",current_state=state)
    assert ready_plans(store,current_state=state)==[]
    with pytest.raises(ValueError):review_plan(store,plan["id"],approve=True,note="Cannot overwrite rejection",current_state=state)
    assert len(store.all("plan_review"))==1


@pytest.mark.parametrize("field",["rationale","alternatives","comparison_condition_id","return_condition","user_direction_conflict"])
def test_incomplete_assessment_not_accepted(store,reviewed,state,assessment,field):
    assessment.pop(field)
    with pytest.raises(ValueError):propose_plan(store,reviewed["hypotheses"][0],state_snapshot=state,assessment=assessment)


def test_snapshot_hash_is_order_independent(state):
    assert state_digest(state)==state_digest(dict(reversed(list(state.items()))))


def test_retain_cannot_hide_axis_switch(store,reviewed,state,assessment):
    assessment["axis_action"]="retain"
    with pytest.raises(ValueError,match="preserve"):
        propose_plan(store,reviewed["hypotheses"][0],state_snapshot=state,assessment=assessment)


def test_cli_and_wiki_show_plan_without_applying(store,reviewed,state,assessment,tmp_path,capsys):
    from research_knowledge.cli import main
    state_file=tmp_path/"state.json";state_file.write_text(json.dumps(state),encoding="utf-8")
    spec_file=tmp_path/"assessment.json";spec_file.write_text(json.dumps(assessment),encoding="utf-8")
    argv=["--data",str(store.root)]
    assert main(argv+["plan",reviewed["hypotheses"][0],"--state",str(state_file),"--assessment",str(spec_file)])==2
    assert 'Legacy planning CLI' in capsys.readouterr().err
    assert store.all('plan')==[]
    # Construct a historical fixture via the trusted low-level archive API;
    # history remains readable but legacy CLI cannot approve/execute it.
    plan=propose_plan(store,reviewed['hypotheses'][0],state_snapshot=state,assessment=assessment)
    assert main(argv+["list","plan"])==0
    assert json.loads(capsys.readouterr().out)[0]['id']==plan['id']
    assert main(argv+["plan-review",plan["id"],"--state",str(state_file),"--decision","approve","--note","Synthetic isolated test"])==2
    capsys.readouterr()
    assert main(argv+["plans-ready","--state",str(state_file)])==2
    capsys.readouterr()
    assert store.get('plan',plan['id'])['status']=='pending_plan_review' and not store.all('plan_review')
    export_wiki(store,tmp_path/"vault")
    assert (tmp_path/"vault"/"plans"/(plan["id"]+".md")).exists()
    assert json.loads(state_file.read_text(encoding="utf-8"))==state

def test_unknown_insights_cannot_be_approved(store,reviewed,state,assessment):
    state["user_insights"]={"status":"not_in_snapshot","execution_blocked_until_refreshed":True}
    plan=propose_plan(store,reviewed["hypotheses"][0],state_snapshot=state,assessment=assessment)
    with pytest.raises(ValueError,match="insight state is unknown"):
        review_plan(store,plan["id"],approve=True,note="Cannot assume no pending insight",current_state=state)
    assert ready_plans(store,current_state=state)==[]
