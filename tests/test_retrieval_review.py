import copy
import pytest
from research_knowledge.passages import heading, build_passages, prepare_paper
from research_knowledge.retrieval import expand_query
from research_knowledge.analysis import analyze, validate_output
from research_knowledge.review import review_analysis, planning_hypotheses


def block(i,text,*,page=1,y=100,x=40,section="unclassified"):
    return {"id":f"E-{i:03}","paper_id":"P-test","kind":"text","text":text,"page":page,"bbox":[x,y,x+220,y+12],
            "method":"native","quality":"unverified","asset":None,"section":section}


@pytest.mark.parametrize("text,expected",[("Results","results"),("6 Results","results"),("6\nResults","results"),
    ("6.3 English Constituency Parsing","english constituency parsing"),("results to the base model.",None),
    ("This section describes training",None),("Results show our improvement",None),("References [1]",None)])
def test_strict_headings(text,expected):
    assert heading(text)==expected


def test_grouping_preserves_spans_boundaries_and_reference_roles():
    paper={"id":"P-test","pages":[{"page":1,"width":600},{"page":2,"width":600}]}
    raw=[block(1,"6 Results",y=60),block(2,"The experiment compares baseline accuracy under fixed conditions.",y=100),
         block(3,"The same validation split is preserved for a controlled comparison.",y=117),
         block(4,"Next page observations must not merge into the previous page.",page=2,y=40),
         block(5,"References",page=2,y=100),block(6,"[1] Prior method and experimental results.",page=2,y=130)]
    p,items=build_passages(copy.deepcopy(paper),copy.deepcopy(raw))
    passages=[e for e in items if e["kind"]=="passage"]
    joined=next(b for b in passages if len(b["source_spans"])==2)
    assert [s["evidence_id"] for s in joined["source_spans"]]==["E-002","E-003"]
    assert all(len({s["page"] for s in b["source_spans"]})==1 for b in passages)
    assert p["passage_stats"]["source_chars"]==sum(len(e["text"]) for e in raw)==p["passage_stats"]["covered_source_chars"]
    assert next(e for e in items if e["id"]=="E-006")["role"]=="reference"
    assert [x["id"] for x in build_passages(copy.deepcopy(paper),copy.deepcopy(raw))[1]]==[x["id"] for x in items]


def test_migration_keeps_original_ids_and_is_idempotent(store,seeded):
    p,e,r=seeded
    first=prepare_paper(store,p["id"])
    ids={x["id"] for x in store.all("evidence")}
    assert store.get("evidence",e["id"])["text"]==e["text"]
    assert first["source_chars"]==first["covered_source_chars"]
    prepare_paper(store,p["id"])
    assert {x["id"] for x in store.all("evidence")}==ids


def test_bilingual_topic_and_explicit_unknown():
    q=expand_query("라벨 스무딩이 정확도에 미치는 영향은?")
    assert {"label","smoothing","accuracy"}.issubset(q["terms"])
    assert q["method"]=="offline_bilingual_glossary_plus_lexical"
    assert expand_query("알려지지않은새로운전문용어")["unsupported_korean_only"]


def test_focused_query_drops_reference_author_and_generic_accuracy(store):
    paper={"id":"P-test"}
    data=[block(1,"Label smoothing improves accuracy under these experimental conditions."),
          block(2,"The unrelated baseline accuracy is high in this experiment."),
          block(3,"[1] Label smoothing accuracy, Author, 2020.",section="references"),
          block(4,"Equal contribution: label smoothing accuracy, listing order is random.")]
    paper,data=build_passages(paper,data)
    store.save_paper(paper,data)
    hits=store.search("라벨 스무딩이 정확도에 미치는 영향은")
    assert hits and all("Label smoothing improves" in h["text"] for h in hits)
    assert all(h["retrieval"]["role"]=="body" for h in hits)
    assert hits[0]["source_spans"][0]["evidence_id"]=="E-001"


def test_explicit_reference_query_can_retrieve_reference(store):
    paper,data=build_passages({"id":"P-test"},[block(1,"References"),block(2,"[1] Adam optimizer is described by the cited authors.",y=130)])
    store.save_paper(paper,data)
    assert any(x["role"]=="reference" for x in store.search("참고문헌 Adam"))


def test_column_boundary_not_crossed():
    p,items=build_passages({"id":"P-test","pages":[{"page":1,"width":600}]},
                         [block(1,"Left column baseline experimental evidence.",x=40),block(2,"Right column separate experimental evidence.",x=340,y=116)])
    assert all(len(e["source_spans"])==1 for e in items if e["kind"]=="passage")


class ClaimsProvider:
    def analyze(self,context,selected,image_paths):
        e=selected[0]
        return {"claims":[{"text":"This method guarantees improvement for every dataset.","quote":e["text"],"evidence_id":e["id"]}],
                "hypotheses":[{"title":"Test proposal","change":"One change","conditions":"Transfer unverified","test":"Same split","reject_if":"No gain","evidence_ids":[e["id"]]}]},{}


def model_proposal(store,seeded,context):
    p,e,r=seeded
    a=analyze(store,p["id"],r["id"],context,provider=ClaimsProvider(),use_external=True)
    return a,store.get("hypothesis",a["hypotheses"][0])


def test_unfounded_universal_claim_never_auto_enters_planning(store,seeded,context):
    a,h=model_proposal(store,seeded,context)
    assert a["claims"][0]["risk_flags"]==["universal_or_guaranteed_claim_requires_review"]
    assert a["claims"][0]["verification"]=="quote_present_semantics_unverified"
    assert h["status"]=="pending_evidence_review" and not h["planning_eligible"]
    assert planning_hypotheses(store)==[]


def test_claim_only_review_does_not_approve_application_plan(store,seeded,context):
    a,h=model_proposal(store,seeded,context)
    review_analysis(store,a["id"],claim_ids=["C-1"],hypothesis_ids=[],approve=True,note="Fixture only: pretend human checked source",source_checked=True)
    assert planning_hypotheses(store)==[]
    review_analysis(store,a["id"],claim_ids=[],hypothesis_ids=[h["id"]],approve=True,note="Fixture only: user checks transfer assumptions",source_checked=True)
    assert planning_hypotheses(store)[0]["id"]==h["id"]
    assert store.get("hypothesis",h["id"])["status"]=="untested"


def test_reject_removes_eligibility_without_erasing_review_history(store,seeded,context):
    a,h=model_proposal(store,seeded,context)
    kwargs=dict(claim_ids=["C-1"],hypothesis_ids=[h["id"]],source_checked=True)
    review_analysis(store,a["id"],**kwargs,approve=True,note="Synthetic initial review")
    review_analysis(store,a["id"],claim_ids=["C-1"],hypothesis_ids=[],source_checked=True,approve=False,note="Synthetic correction: source does not support universal claim")
    assert not planning_hypotheses(store) and len(store.all("review"))==2
    assert store.get("hypothesis",h["id"])["evidence_review_status"]=="rejected"


@pytest.mark.parametrize("bad",[{"source_checked":False,"note":"No check"},{"source_checked":True,"note":""}])
def test_human_review_requires_explicit_source_check(store,seeded,context,bad):
    a,h=model_proposal(store,seeded,context)
    with pytest.raises(ValueError):review_analysis(store,a["id"],claim_ids=["C-1"],hypothesis_ids=[],approve=True,**bad)
    assert not planning_hypotheses(store)


def test_review_scope_cannot_cross_analyses(store,seeded,context):
    a,h=model_proposal(store,seeded,context)
    with pytest.raises(ValueError):review_analysis(store,a["id"],claim_ids=["C-999"],hypothesis_ids=[],approve=True,note="Invalid IDs",source_checked=True)


def test_numbers_outside_quote_get_review_flag(seeded):
    p,e,r=seeded
    output=validate_output({"claims":[{"text":"Accuracy is 99.99 percent.","quote":e["text"],"evidence_id":e["id"]}],"hypotheses":[]},[e])
    assert "claim_numbers_not_in_quote" in output["claims"][0]["risk_flags"]
    assert not output["planning_eligible"]


def test_superseded_passage_does_not_return_after_reindex(store,seeded):
    p,e,r=seeded
    old=dict(e,id="B-old",kind="passage",role="body",text="ObsoleteUniqueWord baseline evidence")
    store.save_paper(p,[e,old])
    prepare_paper(store,p["id"])
    assert store.get("evidence","B-old")["superseded"]
    store.rebuild_index()
    assert store.search("ObsoleteUniqueWord")==[]
    assert store.get("evidence",e["id"])["text"]==e["text"]
