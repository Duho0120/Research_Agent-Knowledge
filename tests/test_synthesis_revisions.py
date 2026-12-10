from copy import deepcopy
import pytest
from test_synthesis import corpus,Model
from conftest import qualify_fixture_source
from research_knowledge.synthesis import synthesize,review_synthesis
from research_knowledge.synthesis_revisions import prepare_revision,check_revision,request_revision,review_revision
from research_knowledge.exploration import checked_synthesis
from research_knowledge.round_memory import search_memory


@pytest.fixture
def revision_case(store,corpus):
    c,req,specs=corpus;qualify_fixture_source(store,specs[1]['paper_id'])
    draft=synthesize(store,c['id'],request_id=req['id'],provider=Model())
    def revise(o,p):o['idea_reviews'][0]['verdict']='revise'
    base=review_synthesis(store,draft['id'],request_id=req['id'],provider=Model(revise))
    output=deepcopy(base['output']);output['ideas'][0]['expected_benefit']='Explicit local test, not guaranteed source transfer'
    packet=prepare_revision(store,base['id'],output=output,note='Synthetic correction, not real paper evidence')
    return base,packet,output


def test_revised_idea_requires_new_review_and_preserves_original(store,revision_case,tmp_path):
    base,p,o=revision_case
    with pytest.raises(ValueError):checked_synthesis(store,base['id'],'I-1')
    req=request_revision(store,p['id'],model='test-model',origin='user',intent='Synthetic one-review permission')
    assert req['scope']['max_calls']==1
    r=review_revision(store,p['id'],request_id=req['id'],provider=Model())
    assert r['status']=='reviewed_synthesis' and r['origin']=='researcher_revision_independently_model_reviewed'
    assert store.get('paper_synthesis',base['id'])['review_output']['idea_reviews'][0]['verdict']=='revise'
    checked_synthesis(store,r['id'],'I-1')
    assert any(x['source_id']==r['id'] for x in search_memory(store,r['project_id'],'controlled baseline'))
    from research_knowledge.wiki import export_wiki
    export_wiki(store,tmp_path/'vault')
    text=(tmp_path/'vault'/'syntheses'/(r['id']+'.md')).read_text(encoding='utf-8')
    assert '연구자 수정안과 새 독립 검토' in text and p['id'] in text and base['id'] in text
    assert (tmp_path/'vault'/'synthesis_revisions'/(p['id']+'.md')).exists()



def test_rejected_revision_never_passes_family_gate(store,revision_case):
    base,p,o=revision_case;req=request_revision(store,p['id'],model='test-model',origin='user',intent='Synthetic review')
    def reject(out,payload):out['idea_reviews'][0]['verdict']='reject'
    r=review_revision(store,p['id'],request_id=req['id'],provider=Model(reject))
    with pytest.raises(ValueError):checked_synthesis(store,r['id'],'I-1')


@pytest.mark.parametrize('mutation',['quote','paper_decision','idea_id','role'])
def test_cannot_replace_evidence_or_idea_under_revision_scope(store,revision_case,mutation):
    base,p,o=revision_case
    if mutation=='quote':o['ideas'][0]['paper_basis'][0]['quote']='Invented quote'
    if mutation=='paper_decision':o['paper_assessments'][0]['decision']='read_more'
    if mutation=='idea_id':o['ideas'][0]['id']='new-method'
    if mutation=='role':o['ideas'][0]['contributions'][0]['role']='evaluation'
    with pytest.raises(ValueError):prepare_revision(store,base['id'],output=o,note='Synthetic')


def test_agent_permission_stays_pending(store,revision_case):
    base,p,o=revision_case;req=request_revision(store,p['id'],model='test-model',origin='agent');m=Model()
    with pytest.raises(PermissionError):review_revision(store,p['id'],request_id=req['id'],provider=m)
    assert not m.calls


def test_changed_base_or_wrong_packet_blocks_review(store,revision_case):
    base,p,o=revision_case
    other=prepare_revision(store,base['id'],output=o,note='Different correction packet')
    req=request_revision(store,p['id'],model='test-model',origin='user',intent='Synthetic review');m=Model()
    with pytest.raises(ValueError):review_revision(store,other['id'],request_id=req['id'],provider=m)
    assert not m.calls
    t=store.get('task',base['generation_task_id']);t['status']='failed';store.put('task',t)
    with pytest.raises(ValueError):check_revision(store,p['id'])


def test_no_second_call_under_same_revision_permission(store,revision_case):
    base,p,o=revision_case;req=request_revision(store,p['id'],model='test-model',origin='user',intent='Synthetic review')
    m=Model();review_revision(store,p['id'],request_id=req['id'],provider=m)
    with pytest.raises((ValueError,PermissionError)):review_revision(store,p['id'],request_id=req['id'],provider=m)
    assert len(m.calls)==1
