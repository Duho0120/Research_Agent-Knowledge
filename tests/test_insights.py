from copy import deepcopy
import json
import pytest
from research_knowledge.insights import prepare_insight,request_insight,extract_insights,review_insights,check_bundle
from research_knowledge.followups import queue_followups
from research_knowledge.round_memory import search_memory,prepare_round_context
from research_knowledge.store import digest


class Fake:
    model='test-model';last_usage={};last_metadata={}
    def __init__(self,change=None):self.change=change;self.calls=[]
    def json_call(self,**kwargs):
        self.calls.append(kwargs)
        p=json.loads(kwargs['content'][0]['text']);e=p['source_evidence'][0]
        if kwargs['name']=='experiment_insight_extraction':
            out={'answer_status':'ideas_found','why':'Fixture idea related to the stated problem, not a measured improvement',
                 'reading_assessment':{'sufficiency_reason':'Enough for a draft under supplied conditions','gaps':[],'unreviewed_scope':'Other paper sections were not read'},
                 'ideas':[{'id':'I-1','title':'Test one controlled change','proposed_change':'One context-specific change',
                           'expected_benefit':'Possible lower error, not measured','mechanism':'Interpretation separate from paper statement',
                           'transfer_conditions':'Keep the supplied comparison fixed','differences':'Different data and task; transfer uncertain',
                           'comparison':'Compare against current baseline on identical held-out samples','reject_if':'Reject if no paired gain',
                           'paper_basis':[{'evidence_id':e['id'],'quote':e['text'],'paper_statement':'The paper compares a baseline under a fixed split'}]}],
                 'followups':[]}
        else:
            assert 'proposed_ideas' in p and 'analysis' not in p and 'claim_audit' not in kwargs['schema']['properties']
            out={'idea_reviews':[{'idea_id':'I-1','verdict':'keep','reason':'Worth discussing under stated conditions, not execution approval','evidence_id':e['id'],'quote':e['text']}],
                 'overall_reason':'One supplied idea reviewed','unreviewed_scope':'Other paper claims and empirical effect unreviewed','followups':[]}
        if self.change:self.change(out,p)
        return out,{'input_tokens':80,'output_tokens':30,'total_tokens':110}


def setup(store,seeded,project='image-classification',visual=False):
    paper,e,unused=seeded
    paper['page_count']=7;store.put('paper',paper)
    if visual:
        from PIL import Image
        Image.new('RGB',(20,20),'white').save(store.root/'figure.png')
        e['asset']='figure.png';store.put('evidence',e)
    context={'project_id':project,'round_id':'round-2','experiment_id':'run-2','question':'experimental results baseline accuracy',
             'objective':'Improve the supplied task metric','problem':'Baseline error persists; seek a justified experiment idea',
             'constraints':['One primary change; no external integration'],'active_axis':'features',
             'previous_attempts':[{'change':'old attempt','result':'no improvement'}]}
    b=prepare_insight(store,paper_id=paper['id'],context=context,evidence_ids=[e['id']],visual_evidence_ids=[e['id']] if visual else [])
    req=request_insight(store,b['id'],origin='user',model='test-model',intent='Fixture permits extraction and review')
    return b,req


@pytest.mark.parametrize('project',['image-classification','text-retrieval','battery-materials'])
def test_generic_insights_need_no_whole_analysis_or_bike_protocol(store,seeded,project):
    b,r=setup(store,seeded,project);p=Fake();before=deepcopy(b['context'])
    draft=extract_insights(store,b['id'],request_id=r['id'],provider=p)
    result=review_insights(store,draft['id'],request_id=r['id'],provider=p)
    assert result['status']=='reviewed_insights' and store.all('analysis')==[]
    assert b['context']==before and not result['execution_authority'] and not result['planning_eligible']
    assert not result['whole_paper_reviewed'] and b['reading_scope']['pages_not_supplied']==[2,3,4,5,6,7]
    assert 'Bike' not in json.dumps([json.loads(c['content'][0]['text']) for c in p.calls])
    assert store.all('audit_protocol')==[] and store.all('execution_approval')==[]
    assert store.get('request',r['id'])['usage']['calls']==2
    pack=prepare_round_context(store,project_id=project,round_id='next',question='baseline accuracy',constraints=['reference only'])
    assert any(c['source_id']==result['id'] for c in pack['hits']+pack['project_cautions'])
    assert search_memory(store,'unrelated-project','baseline accuracy')==[]


def test_followup_routing_does_not_make_information_or_execution_into_search(store):
    kinds=['state_confirmation','execution_permission','paper_search','source_review','deeper_reading']
    result=[]
    for kind in kinds:
        needs=[{'kind':kind,'query':'Need '+kind,'reason':'Explicit missing condition','blocking_for_plan':True}]
        result+=queue_followups(store,needs,source_kind='fixture',source_id='same',model='test-model')
        assert queue_followups(store,needs,source_kind='fixture',source_id='same',model='test-model')[0]['id']==result[-1]['id']
    assert len(result)==5 and len(store.all('request'))==1
    assert result[2]['request_id'] and all(not f['request_id'] for f in result[:2]+result[3:])
    assert all(not f['execution_authorized'] and not f['external_search_authorized'] for f in result)
    assert store.all('request')[0]['status']=='pending' and store.all('request')[0]['usage']['calls']==0
    with pytest.raises(ValueError):queue_followups(store,[{'query':'untyped','reason':'x','blocking_for_plan':True}],source_kind='x',source_id='x',model='test-model')


@pytest.mark.parametrize('status',['no_transfer','insufficient_evidence'])
def test_no_useful_idea_is_valid_and_retrievable_without_unnecessary_review(store,seeded,status):
    b,r=setup(store,seeded)
    def change(o,p):
        o['ideas']=[];o['answer_status']=status;o['reading_assessment']['gaps']=['Missing relevant methods'] if status=='insufficient_evidence' else []
        o['followups']=[{'kind':'deeper_reading','query':'Read missing conditions','reason':'Need source context','blocking_for_plan':True}]
    p=Fake(change);record=extract_insights(store,b['id'],request_id=r['id'],provider=p)
    assert record['status']==status and len(p.calls)==1 and not store.all('analysis')
    with pytest.raises(ValueError):review_insights(store,record['id'],request_id=r['id'],provider=p)
    assert len(p.calls)==1 and store.all('followup')[0]['request_id'] is None
    assert any(c['source_id']==record['id'] for c in search_memory(store,b['project_id'],'baseline'))


@pytest.mark.parametrize('mutation',['quote','outside_id','contradictory_status','missing_conditions','untyped_followup'])
def test_invalid_ideas_quarantined_with_usage_not_indexed(store,seeded,mutation):
    b,r=setup(store,seeded)
    def change(o,p):
        if mutation=='quote':o['ideas'][0]['paper_basis'][0]['quote']='Fabricated supporting claim with no source'
        if mutation=='outside_id':o['ideas'][0]['paper_basis'][0]['evidence_id']='outside'
        if mutation=='contradictory_status':o['answer_status']='no_transfer'
        if mutation=='missing_conditions':o['ideas'][0]['transfer_conditions']=''
        if mutation=='untyped_followup':o['followups']=[{'query':'unclear','reason':'missing type','blocking_for_plan':True}]
    record=extract_insights(store,b['id'],request_id=r['id'],provider=Fake(change))
    assert record['status']=='extraction_failed' and store.all('provider_output')
    assert store.get('request',r['id'])['usage']['calls']==1
    assert not store.all('knowledge_binding') and not store.all('followup')


def test_agent_proposed_insight_reading_waits_for_user(store,seeded):
    b,r=setup(store,seeded);pending=request_insight(store,b['id'],origin='agent',model='test-model');p=Fake()
    with pytest.raises(PermissionError):extract_insights(store,b['id'],request_id=pending['id'],provider=p)
    assert not p.calls and store.get('request',pending['id'])['usage']['calls']==0


def test_draft_or_sources_changed_before_review_blocks_another_call(store,seeded):
    b,r=setup(store,seeded);p=Fake();draft=extract_insights(store,b['id'],request_id=r['id'],provider=p)
    e=store.get('evidence','E-fixture');e['text']+=' Changed methods';store.put('evidence',e)
    with pytest.raises(ValueError):review_insights(store,draft['id'],request_id=r['id'],provider=p)
    assert len(p.calls)==1


def test_source_changed_during_extraction_is_not_accepted(store,seeded):
    b,r=setup(store,seeded)
    def change(o,p):
        e=store.get('evidence','E-fixture');e['text']='changed while model ran';store.put('evidence',e)
    result=extract_insights(store,b['id'],request_id=r['id'],provider=Fake(change))
    assert result['status']=='extraction_failed'


def test_changed_question_cannot_reuse_paid_scope(store,seeded):
    b,r=setup(store,seeded);b['context']['question']='Outside research scope';store.put('insight_bundle',b);p=Fake()
    with pytest.raises(ValueError):extract_insights(store,b['id'],request_id=r['id'],provider=p)
    assert not p.calls


def test_explicit_vision_uses_existing_asset_and_is_counted_once(store,seeded):
    b,r=setup(store,seeded,visual=True);p=Fake();draft=extract_insights(store,b['id'],request_id=r['id'],provider=p)
    review_insights(store,draft['id'],request_id=r['id'],provider=p)
    assert any(c['type']=='input_image' for c in p.calls[0]['content'])
    assert not any(c['type']=='input_image' for c in p.calls[1]['content'])
    assert store.get('request',r['id'])['usage']=={'calls':2,'images':1}
    assert [c['image_count'] for c in store.all('usage') if c.get('kind')=='provider_call'].count(1)==1


def test_image_budget_blocks_before_provider(store,seeded):
    b,r=setup(store,seeded,visual=True);r['scope']['max_images']=0;store.put('request',r);p=Fake()
    with pytest.raises(PermissionError):extract_insights(store,b['id'],request_id=r['id'],provider=p)
    assert not p.calls and store.get('request',r['id'])['usage']['calls']==0


def test_rejected_idea_returns_as_caution_and_revoked_source_disappears(store,seeded):
    b,r=setup(store,seeded);draft=extract_insights(store,b['id'],request_id=r['id'],provider=Fake())
    def reject(o,p):o['idea_reviews'][0]['verdict']='reject';o['idea_reviews'][0]['reason']='Baseline is simpler; transfer not justified'
    result=review_insights(store,draft['id'],request_id=r['id'],provider=Fake(reject))
    cards=search_memory(store,b['project_id'],'baseline')
    assert any(c['source_id']==result['id'] and c['role']=='caution' and 'reject' in c['text'] for c in cards)
    e=store.get('evidence','E-fixture');e['superseded']=True;store.put('evidence',e)
    assert not search_memory(store,b['project_id'],'baseline')


def test_duplicate_or_partial_review_is_rejected(store,seeded):
    b,r=setup(store,seeded);draft=extract_insights(store,b['id'],request_id=r['id'],provider=Fake())
    def invalid(o,p):o['idea_reviews']*=2
    result=review_insights(store,draft['id'],request_id=r['id'],provider=Fake(invalid))
    assert result['status']=='insight_review_failed' and not store.all('knowledge_binding')


def test_new_cli_and_wiki_expose_scope_and_unverified_ideas(store,seeded,tmp_path,capsys):
    from research_knowledge.cli import main
    from research_knowledge.wiki import export_wiki
    b,r=setup(store,seeded);draft=extract_insights(store,b['id'],request_id=r['id'],provider=Fake())
    result=review_insights(store,draft['id'],request_id=r['id'],provider=Fake())
    assert main(['--data',str(store.root),'list','research_insight'])==0
    assert result['id'] in capsys.readouterr().out
    vault=tmp_path/'vault';export_wiki(store,vault)
    page=(vault/'insights'/(result['id']+'.md')).read_text(encoding='utf-8')
    assert b['id'] in page and '실험 실행 허가' in page and 'reject_if' in page
    assert 'whole_paper_reviewed' in (vault/'reading_scopes'/(b['id']+'.md')).read_text(encoding='utf-8')
    assert result['id'] in (vault/'README.md').read_text(encoding='utf-8')

def test_source_projection_preserves_full_text_and_local_provenance(store,seeded):
    from research_knowledge.insights import model_source_evidence
    p,e,r=seeded;e['source_spans']=[{'evidence_id':'raw-'+str(i),'bbox':[0,0,1,1]} for i in range(100)]
    e['text']='Complete source text with original punctuation and Unicode α. '*200
    e['source_ids']=['raw-'+str(i) for i in range(100)]
    before=deepcopy(e);view=model_source_evidence([e])[0]
    assert view['text']==e['text'] and view['id']==e['id'] and view['page']==e['page']
    assert 'source_spans' not in view and 'source_ids' not in view and e==before
    assert view['source_trace_preserved_locally'] is True


def test_api_schema_caps_match_runtime_limits_for_any_project():
    from research_knowledge.insights import INSIGHT_SCHEMA,INSIGHT_REVIEW_SCHEMA
    assert INSIGHT_SCHEMA['properties']['ideas']['maxItems']==3
    assert INSIGHT_SCHEMA['properties']['followups']['maxItems']==3
    assert INSIGHT_REVIEW_SCHEMA['properties']['followups']['maxItems']==3


@pytest.mark.parametrize('project',['bike-fixture','image-fixture','language-fixture','materials-fixture'])
def test_no_transfer_with_hold_idea_and_four_followups_is_rejected_in_every_domain(store,seeded,project):
    b,r=setup(store,seeded,project)
    def inconsistent(o,p):
        o['answer_status']='no_transfer'
        o['followups']=[{'kind':'state_confirmation','query':'Missing condition '+str(i),'reason':'Fixture','blocking_for_plan':True} for i in range(4)]
    result=extract_insights(store,b['id'],request_id=r['id'],provider=Fake(inconsistent))
    assert result['status']=='extraction_failed'
    task=store.get('task',result['generation_task_id'])
    assert task['failure_diagnostic']['reason_code']=='followup_limit_exceeded'
    assert not store.all('knowledge_binding') and not store.all('followup')
