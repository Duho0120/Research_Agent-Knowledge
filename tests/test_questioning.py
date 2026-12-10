from copy import deepcopy
import json
from pathlib import Path
import pytest
from research_knowledge.questioning import prepare_questions, check_questions, questions_markdown
from research_knowledge.cli import main

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "questioning"

def snapshot(name="bike"):
    return json.loads((EXAMPLES / (name + ".json")).read_text(encoding="utf-8"))

@pytest.mark.parametrize("name", ["bike", "vision", "rag", "materials"])
def test_different_domains_keep_their_own_question_context(store, name):
    s = snapshot(name)
    result = prepare_questions(store, s)
    q = result["questions"][0]
    assert s["objective"] in q["question"] and s["success_criterion"] in q["question"]
    assert s["gaps"][0]["unknown"] in q["question"]
    assert q["observation_refs"][0]["source_ref"] == s["observations"][0]["source_ref"]
    assert q["constraints"] == s["constraints"] and q["axis_action"] == "undecided"
    if name != "bike":
        assert "RMSLE" not in q["question"]
    assert result["snapshot"] == s

def test_arbitrary_domain_needs_no_domain_keyword_or_protocol(store):
    s = snapshot("materials")
    s.update(objective="陌生领域Ωの収率改善", current_axis="自由軸")
    s["gaps"][0]["unknown"] = "未知现象ζの成立条件"
    q = prepare_questions(store, s)["questions"][0]
    assert s["objective"] in q["question"] and "未知现象ζ" in q["question"]

def test_knowledge_empirical_and_state_do_not_all_become_paper_requests(store):
    result = prepare_questions(store, snapshot())
    assert [q["kind"] for q in result["questions"]] == ["knowledge", "empirical", "state"]
    assert result["questions"][2]["status"] == "needs_context"
    assert result["questions"][2]["route_hint"] == "clarify_context_first"
    assert not result["provider_calls"] and not result["next_step_executed"]
    for kind in ("request", "task", "literature_need", "reading_intent", "plan", "hypothesis"):
        assert not store.all(kind)

def test_no_supplied_gap_does_not_force_questions(store):
    r = prepare_questions(store, snapshot("no-gap"))
    assert not r["questions"] and r["status"] == "no_question_identified_from_supplied_gaps"
    assert "실험에 문제가 없다는 판정은 아닙니다" in questions_markdown(r)

def test_hypothesis_or_absent_observation_remains_conditional(store):
    s = snapshot("hypothesis")
    assert prepare_questions(store, s)["questions"][0]["premise"] == "conditional_unverified"
    s["gaps"][0]["observation_ids"] = []
    assert prepare_questions(store, s)["questions"][0]["premise"] == "conditional_unverified"

@pytest.mark.parametrize("mutation", ["reference", "duplicate", "kind", "blank", "missing_list", "verified"])
def test_invalid_context_is_rejected_without_record_creation(store, mutation):
    s = snapshot()
    if mutation == "reference": s["gaps"][0]["observation_ids"] = ["unknown"]
    if mutation == "duplicate": s["gaps"].append(deepcopy(s["gaps"][0]))
    if mutation == "kind": s["gaps"][0]["kind"] = "paper_search_approved"
    if mutation == "blank": s["objective"] = " "
    if mutation == "missing_list": del s["constraints"]
    if mutation == "verified": s["observations"][0]["status"] = "verified"
    with pytest.raises(ValueError): prepare_questions(store, s)
    assert not store.all("experiment_questions")

@pytest.mark.parametrize("field", ["round_id", "current_axis", "success_criterion", "constraints"])
def test_changed_context_cannot_reuse_old_questions(store, field):
    s = snapshot();r = prepare_questions(store, s)
    assert check_questions(store, r["id"], s) == r
    s[field] = ["changed"] if field == "constraints" else "changed"
    with pytest.raises(ValueError, match="context changed"): check_questions(store, r["id"], s)

def test_questions_do_not_mutate_caller_snapshot(store):
    s = snapshot();before = deepcopy(s)
    r = prepare_questions(store, s)
    r["snapshot"]["constraints"].append("later")
    assert s == before

def test_cli_creates_readable_stage_one_output_without_further_actions(tmp_path, capsys):
    output = tmp_path / "questions.md"
    assert main(["--data", str(tmp_path / "store"), "experiment-questions", "--snapshot", str(EXAMPLES / "vision.json"), "--output", str(output)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["method"] == "structured_gap_to_question_rules_not_llm_log_understanding"
    text = output.read_text(encoding="utf-8")
    assert "야간" in text and "RMSLE" not in text and "기존 개선축 변경: 미결정" in text
