import pytest
from research_knowledge.approval import create_request, decide, authorize, reserve_call, ApprovalRequired
from research_knowledge.extraction import extract_pdf
from research_knowledge.store import digest


def request(store,origin="agent",**kwargs):
    return create_request(store,origin=origin,operation="analyze",question="Question",reason="Stagnant experiments",paper_sha="a"*64,**kwargs)


def test_agent_always_pending(store):
    r=request(store,intent="An agent pretending to attach")
    assert r["status"]=="pending" and r["decision_by"] is None


def test_pending_ingest_has_no_paper_side_effect(store,tmp_path):
    p=tmp_path/"paper.pdf";p.write_bytes(b"not even parsed before approval")
    r=create_request(store,origin="agent",operation="analyze",question="q",reason="r",paper_sha=digest(p.read_bytes()))
    with pytest.raises(ApprovalRequired):
        extract_pdf(store,p,r["id"])
    assert store.all("paper")==[] and not (store.root/"originals").exists()


def test_user_instruction_required(store):
    with pytest.raises(ValueError):request(store,origin="user")


def test_user_direct_instruction_no_second_approval(store):
    r=request(store,origin="user",intent="Analyze attached PDF")
    assert authorize(store,r["id"],operation="analyze",paper_sha="a"*64)["status"]=="approved"


@pytest.mark.parametrize("approve,status",[(True,"approved"),(False,"denied")])
def test_user_decision(store,approve,status):
    r=request(store)
    assert decide(store,r["id"],approve=approve,note="User choice")["status"]==status
    with pytest.raises(ValueError):decide(store,r["id"],approve=True,note="Cannot change existing scope")


def test_denied_cannot_execute(store):
    r=request(store);decide(store,r["id"],approve=False,note="No")
    with pytest.raises(ApprovalRequired):authorize(store,r["id"],operation="analyze")


@pytest.mark.parametrize("kwargs",[{"operation":"search"},{"operation":"analyze","paper_sha":"other"},{"operation":"analyze","external":True}])
def test_scope_mismatch(store,kwargs):
    r=request(store,origin="user",intent="Only attached paper, locally")
    with pytest.raises(ApprovalRequired):authorize(store,r["id"],**kwargs)


def test_missing_reply_stays_pending_on_restart(store):
    from research_knowledge.store import Store
    r=request(store)
    assert Store(store.root).get("request",r["id"])["status"]=="pending"


def test_call_budget_and_failed_attempts_count(store):
    r=request(store,origin="user",intent="Allow model",external=True,model="test",max_calls=1,max_images=1)
    reserve_call(store,r["id"],paper_sha="a"*64,images=1)
    with pytest.raises(ApprovalRequired):reserve_call(store,r["id"],paper_sha="a"*64)
    assert store.get("request",r["id"])["usage"]=={"calls":1,"images":1}


def test_image_budget_denial_does_not_consume_call(store):
    r=request(store,origin="user",intent="Allow text",external=True,model="test",max_images=0)
    with pytest.raises(ApprovalRequired):reserve_call(store,r["id"],paper_sha="a"*64,images=1)
    assert store.get("request",r["id"])["usage"]["calls"]==0


def test_external_requires_model(store):
    with pytest.raises(ValueError):request(store,external=True)


def test_concurrent_budget_is_atomic(store):
    from concurrent.futures import ThreadPoolExecutor
    r=request(store,origin="user",intent="Allow three calls",external=True,model="test",max_calls=3,max_images=0)
    def attempt(_):
        try:
            reserve_call(store,r["id"],paper_sha="a"*64)
            return True
        except ApprovalRequired:
            return False
    with ThreadPoolExecutor(max_workers=5) as pool:
        outcomes=list(pool.map(attempt,range(8)))
    assert sum(outcomes)==3
    assert store.get("request",r["id"])["usage"]["calls"]==3
