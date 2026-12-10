from copy import deepcopy
import json
import pytest
from research_knowledge import context_review as cr,experiment_plans as ep
from research_knowledge.insights import prepare_insight
from research_knowledge.round_memory import search_memory,bind_knowledge
from research_knowledge.wiki import export_wiki
from test_experiment_plans import Fake,approved

CASES=[('retrieval',{'corpus':'docs-v1','chunking':{'tokens':512,'overlap':64},'embedding':'encoder-v1','metric':'nDCG@10'},'embedding','encoder-v2'),
       ('vision',{'patient_grouping':'patient-v1','exposure':'fixed','device':'scanner-A','metric':'night_recall'},'device','scanner-B'),
       ('materials',{'composition':{'A':.8,'B':.2},'temperature':375,'atmosphere':'argon','metric':'capacity_retention'},'atmosphere','air')]

def observation(store,project,conditions):
    r={'id':'EM-context','project_id':project,'status':'recorded','observation':'Synthetic source context, not a real paper or experiment',
       'metrics':{},'conditions':deepcopy(conditions),'verification':'synthetic','source_provenance':'fixture://context'}
    store.put('experiment_memory',r);return r

@pytest.mark.parametrize('project,conditions,key,value',CASES)
def test_structurally_different_contexts_matching_changed_missing_and_retrievable(store,tmp_path,project,conditions,key,value):
    old=observation(store,project,conditions)
    same=cr.prepare(store,project_id=project,source_kind='experiment_memory',source_id=old['id'],current_conditions=conditions,
        required_conditions=list(conditions),reason='Synthetic declaration check')
    assert same['comparison']['route']=='same_declared_conditions'
    assert not same['comparison']['future_effect_established'] and not same['execution_authority']
    changed=deepcopy(conditions);changed[key]=value
    diff=cr.prepare(store,project_id=project,source_kind='experiment_memory',source_id=old['id'],current_conditions=changed,
        required_conditions=list(conditions),reason='Synthetic changed condition')
    assert diff['comparison']['changed']==[key]
    assert not diff['comparison']['saved_score_directly_comparable_under_declarations']
    missing=deepcopy(conditions);missing.pop(key)
    m=cr.compare(conditions,missing,list(conditions))
    assert m['unknown']==[key] and m['route']=='needs_condition_review'
    assert any(c['source_id']==diff['id'] for c in search_memory(store,project,key,limit=50))
    export_wiki(store,tmp_path/'vault')
    text=(tmp_path/'vault/context_reviews'/(diff['id']+'.md')).read_text(encoding='utf-8')
    assert key in text and 'RMSLE' not in text and 'GBR' not in text
    assert 'context_reviews/'+diff['id'] in (tmp_path/'vault/README.md').read_text(encoding='utf-8')

@pytest.mark.parametrize('saved,current',[({'x':True},{'x':1}),({'x':1},{'x':1.0}),({'x':{'v':True}},{'x':{'v':1}})])
def test_typed_values_not_coerced(saved,current):
    assert cr.compare(saved,current,['x'])['changed']==['x']

def test_compare_extra_fields_even_if_not_named_required():
    assert cr.compare({'data':'v1','context':'A'},{'data':'v1','context':'B'},['data'])['changed']==['context']
    assert cr.compare({}, {}, ['unreported_condition'])['unknown']==['unreported_condition']
    assert cr.compare({'x':None},{'x':None},['x'])['unknown']==['x']

@pytest.mark.parametrize('required',[[],['x','x'],[''],[1]])
def test_bad_required_condition_keys_rejected(required):
    with pytest.raises(ValueError):cr.compare({}, {}, required)

def test_source_and_current_freshness_and_project_binding(store):
    old=observation(store,'one',{'p':'v1'})
    with pytest.raises(ValueError):cr.prepare(store,project_id='other',source_kind='experiment_memory',source_id=old['id'],current_conditions={'p':'v1'},required_conditions=['p'],reason='Wrong project')
    r=cr.prepare(store,project_id='one',source_kind='experiment_memory',source_id=old['id'],current_conditions={'p':'v1'},required_conditions=['p'],reason='Synthetic')
    with pytest.raises(ValueError):cr.checked(store,r['id'],current_conditions={'p':'v2'})
    old['conditions']['p']='v2';store.put('experiment_memory',old)
    with pytest.raises(ValueError):cr.checked(store,r['id'])
    assert not cr.projection(store,r['id'])['source_current']
    assert search_memory(store,'other','condition')==[]

def test_unscoped_source_needs_explicit_same_project_binding(store):
    old=observation(store,'one',{'p':'v1'});old.pop('project_id');store.put('experiment_memory',old)
    with pytest.raises(ValueError):cr.prepare(store,project_id='one',source_kind='experiment_memory',source_id=old['id'],current_conditions={'p':'v1'},required_conditions=['p'],reason='Synthetic')
    bind_knowledge(store,'one','experiment_memory',old['id'])
    assert cr.prepare(store,project_id='one',source_kind='experiment_memory',source_id=old['id'],current_conditions={'p':'v1'},required_conditions=['p'],reason='Synthetic')['comparison']['route']=='same_declared_conditions'

def plan_case(store,seeded):
    old=observation(store,'generic-context-project',{'evaluation':'grouped-v1','instrument':'A'})
    current={'evaluation':'grouped-v1','instrument':'B'}
    r=cr.prepare(store,project_id=old['project_id'],source_kind='experiment_memory',source_id=old['id'],current_conditions=current,required_conditions=list(current),reason='No imported effect across changed instrument')
    p,e,_=seeded
    b=prepare_insight(store,paper_id=p['id'],context={'project_id':old['project_id'],'round_id':'r','experiment_id':'custom',
      'question':'Which applicability conditions need checking?','objective':'Assess source transfer','problem':'Changed instrument',
      'constraints':['Discussion only'],'execution_conditions':current,'experiment_spec':{'metric':'retention'}},evidence_ids=[e['id']])
    packet=ep.prepare_packet(store,b['id'],observations=[{'id':'O1','statement':'Synthetic changed instrument','provenance':'fixture://observation','verification':'synthetic'}],
        proposal_options=[{'id':'P1','description':'Controlled diagnostic, not a promised gain','origin':'researcher option'}],context_review_id=r['id'])
    return r,old,packet

def test_condition_difference_reaches_plan_and_review_without_forcing_a_trial(store,seeded):
    r,old,packet=plan_case(store,seeded);fake=Fake()
    plan=ep.run_plan(store,packet['id'],request_id=approved(store,packet['id'],'experiment_plan_packet')['id'],provider=fake)
    assert plan['status']=='draft_for_independent_review'
    rp=ep.review_packet(store,plan['id'])
    review=ep.run_plan(store,rp['id'],request_id=approved(store,rp['id'],'experiment_plan_review_packet')['id'],provider=fake)
    assert review['status']=='completed_discussion_review'
    for call in fake.calls:
        payload=json.loads(call['content'][0]['text'])
        assert payload['evidence_context_review']['comparison']['changed']==['instrument']
        assert 'old scores cannot be transferred' in call['instructions']
    assert not store.all('execution_approval') and not store.all('audit_result')

def test_changed_source_blocks_before_provider_dispatch(store,seeded):
    r,old,packet=plan_case(store,seeded);request=approved(store,packet['id'],'experiment_plan_packet');fake=Fake()
    old['conditions']['instrument']='C';store.put('experiment_memory',old)
    with pytest.raises(ValueError):ep.run_plan(store,packet['id'],request_id=request['id'],provider=fake)
    assert not fake.calls and not store.all('task')

def test_cli_projection_offline(store,seeded,capsys):
    from research_knowledge.cli import main
    r,old,p=plan_case(store,seeded)
    assert main(['--data',str(store.root),'context-review-show',r['id']])==0
    assert r['id'] in capsys.readouterr().out
