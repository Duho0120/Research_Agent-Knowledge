from copy import deepcopy
import json
import numpy as np
import pandas as pd
import pytest
from research_knowledge.analysis import analyze
from research_knowledge.autoplanning import request_planning,generate_plan,review_generated_plan,approve_plan_execution,execute_plan
from research_knowledge.round_memory import bind_knowledge,prepare_round_context,search_memory
from research_knowledge.experiment import MODEL_CONFIG,CANDIDATES
from research_knowledge.store import dump,digest
from test_analysis import Provider
from test_critique import Critic
from test_planning import state,assessment


class Planner:
    model='test-model';last_usage={};last_metadata={}
    def __init__(self,assessment,mutate=None):self.assessment=deepcopy(assessment);self.mutate=mutate;self.payload=None
    def json_call(self,**kwargs):
        self.payload=json.loads(kwargs['content'][0]['text'])
        card=self.payload['round_context']['hits'][0]
        cautions=self.payload['round_context']['project_cautions']
        use_cards={c['id']:c for c in [card]+cautions[:1]}
        selected=next(iter(self.payload['protocol_options'])) if self.assessment['decision']=='candidate' else None
        output={'assessment':self.assessment,'selected_protocol_id':selected,
            'evidence_uses':[{'card_id':c['id'],'relevance':'Fixture-only grounded comparison','limitations':'Unverified source; no original integration'} for c in use_cards.values()],
            'additional_research':[]}
        if self.mutate:self.mutate(output)
        return output,{'input_tokens':80,'output_tokens':50}


@pytest.fixture
def setup_plan(store,seeded,context,state,assessment):
    p,e,r=seeded
    a=analyze(store,p['id'],r['id'],context,provider=Provider(),use_external=True)
    bind_knowledge(store,'bike','analysis',a['id'])
    snapshot=dict(state,project_id='bike',round_id='next')
    pack=prepare_round_context(store,project_id='bike',round_id='next',question='baseline accuracy interpretation',constraints=['No original integration'])
    dates=pd.date_range('2012-01-01',periods=72,freq='h')
    df=pd.DataFrame({'datetime':dates,**{k:np.linspace(1,2,72) for k in ['season','holiday','workingday','weather','temp','atemp','humidity','windspeed']},'count':50+np.arange(72)%24})
    path=store.root/'train.csv';df.to_csv(path,index=False)
    spec={'purpose':'standalone_validation_audit','experiment_id':'next','user_authorization':'Fixture explicit isolated comparison',
          'execution_adapter':'bike_temporal_weight_audit_v1','candidates':CANDIDATES,'folds':[{'name':'historical_80_20','type':'chronological_fraction','fraction':.8}],
          'fixed_model_config':MODEL_CONFIG,'dataset_sha256':digest(path.read_bytes())}
    req=request_planning(store,context_id=pack['id'],analysis_id=a['id'],origin='user',model='test-model',intent='Fixture generation and review only')
    return a,pack,snapshot,{'fixed':spec},req,path


def draft(store,setup_plan,assessment,mutate=None):
    a,pack,snapshot,options,req,path=setup_plan
    return generate_plan(store,request_id=req['id'],context_id=pack['id'],analysis_id=a['id'],current_state=snapshot,
                         protocol_options=options,provider=Planner(assessment,mutate))


def test_generation_uses_retrieved_memory_and_preserves_state(store,setup_plan,assessment):
    a,pack,snapshot,options,req,path=setup_plan;before=deepcopy(snapshot);provider=Planner(assessment)
    gp=generate_plan(store,request_id=req['id'],context_id=pack['id'],analysis_id=a['id'],current_state=snapshot,protocol_options=options,provider=provider)
    assert gp['status']=='draft_requires_review' and gp['execution_ready'] is False
    assert provider.payload['round_context']['supporting_evidence']
    assert snapshot==before and not store.all('review') and not store.all('execution_approval')
    assert store.get('request',req['id'])['usage']['calls']==1


def test_invented_card_is_rejected_without_plan_authority(store,setup_plan,assessment):
    gp=draft(store,setup_plan,assessment,lambda out:out['evidence_uses'][0].update(card_id='invented'))
    assert gp['status']=='generation_failed' and gp['output'] is None
    assert len(store.all('provider_output'))>=1 and not store.all('execution_approval')


def test_research_need_creates_pending_user_request_not_search(store,setup_plan,assessment):
    assessment['decision']='hold'
    gp=draft(store,setup_plan,assessment,lambda out:out['additional_research'].append({'kind':'paper_search','query':'residual autocorrelation','reason':'Evidence missing','blocking_for_plan':True}))
    pending=store.get('request',gp['research_request_ids'][0])
    assert pending['origin']=='agent' and pending['status']=='pending' and pending['usage']['calls']==0
    assert store.all('discovery')==[] and gp['status']=='draft_requires_review'


@pytest.mark.parametrize('change',['unknown_insights','blocking_research','duplicate_protocol'])
def test_candidate_rejected_for_missing_context_or_duplicate(store,setup_plan,assessment,change):
    a,pack,snapshot,options,req,path=setup_plan
    mutate=None
    if change=='unknown_insights':snapshot['user_insights']={'status':'unknown'}
    elif change=='blocking_research':mutate=lambda out:out['additional_research'].append({'kind':'deeper_reading','query':'missing','reason':'missing','blocking_for_plan':True})
    else:
        spec=deepcopy(options['fixed']);spec['experiment_id']='different-label'
        store.put('audit_protocol',{'id':'old-protocol','spec':spec})
        store.put('audit_result',{'id':'old-result','protocol_id':'old-protocol','status':'completed'})
    gp=draft(store,setup_plan,assessment,mutate)
    assert gp['status']=='generation_failed'


def test_changed_sources_stop_review_before_paid_call(store,setup_plan,assessment):
    gp=draft(store,setup_plan,assessment);a,pack,snapshot,options,req,path=setup_plan
    e=store.get('evidence','E-fixture');e['text']='Changed source';store.put('evidence',e)
    used=store.get('request',req['id'])['usage']['calls']
    with pytest.raises(ValueError):review_generated_plan(store,gp['id'],request_id=req['id'],current_state=snapshot,provider=Critic(assessment))
    assert store.get('request',req['id'])['usage']['calls']==used


def test_reviewer_can_hold_and_cannot_create_execution_approval(store,setup_plan,assessment):
    gp=draft(store,setup_plan,assessment);a,pack,snapshot,options,req,path=setup_plan
    assessment['decision']='hold'
    critic=Critic(assessment,mutate=lambda out:out.update(standalone_audit_safe=False,blocking_issues=['Needs evidence']))
    gp=review_generated_plan(store,gp['id'],request_id=req['id'],current_state=snapshot,provider=critic)
    assert gp['status']=='reviewed_no_execution'
    hits=search_memory(store,'bike','Needs evidence')
    assert any(c['source_kind']=='grounded_plan' and 'Needs evidence' in c['text'] for c in hits)
    with pytest.raises(ValueError):approve_plan_execution(store,gp['id'],current_state=snapshot,user_intent='Fixture request')


def test_review_input_includes_draft_memory_and_current_state(store,setup_plan,assessment):
    gp=draft(store,setup_plan,assessment);a,pack,snapshot,options,req,path=setup_plan
    class Inspect(Critic):
        def json_call(self,**kwargs):
            p=json.loads(kwargs['content'][0]['text'])['next_round_plan_context']
            assert p['grounded_plan_id']==gp['id'] and p['round_context']['id']==pack['id']
            assert p['current_state']==snapshot and p['draft']['output']['evidence_uses']
            return super().json_call(**kwargs)
    gp=review_generated_plan(store,gp['id'],request_id=req['id'],current_state=snapshot,provider=Inspect(assessment))
    assert gp['status']=='reviewed_candidate_pending_execution_approval' and not gp['execution_ready']
    assert store.all('execution_approval')==[]


def test_full_mock_llm_to_real_synthetic_fit_and_memory_feedback(store,setup_plan,assessment):
    gp=draft(store,setup_plan,assessment);a,pack,snapshot,options,req,path=setup_plan;before=deepcopy(snapshot)
    gp=review_generated_plan(store,gp['id'],request_id=req['id'],current_state=snapshot,provider=Critic(assessment))
    approval=approve_plan_execution(store,gp['id'],current_state=snapshot,user_intent='Fixture user permits independent synthetic execution')
    result=execute_plan(store,approval['id'],current_state=snapshot,train_csv=path)
    assert result['status']=='completed' and result['input_copy_unchanged'] and result['original_state_writes']==0
    assert snapshot==before and store.all('review')==[]
    assert any(c['source_kind']=='audit_result' for c in search_memory(store,'bike','RMSLE'))
    assert store.get('execution_approval',approval['id'])['status']=='completed'
    with pytest.raises(ValueError):execute_plan(store,approval['id'],current_state=snapshot,train_csv=path)


def test_changed_state_after_approval_blocks_fit(store,setup_plan,assessment):
    gp=draft(store,setup_plan,assessment);a,pack,snapshot,options,req,path=setup_plan
    gp=review_generated_plan(store,gp['id'],request_id=req['id'],current_state=snapshot,provider=Critic(assessment))
    approval=approve_plan_execution(store,gp['id'],current_state=snapshot,user_intent='Fixture authorization')
    snapshot['attempts']['sample_weighting']+=1
    with pytest.raises(ValueError):execute_plan(store,approval['id'],current_state=snapshot,train_csv=path)
    assert store.all('audit_result')==[]


def test_user_direction_conflict_needs_separate_confirmation(store,setup_plan,assessment):
    gp=draft(store,setup_plan,assessment);a,pack,snapshot,options,req,path=setup_plan
    assessment['user_direction_conflict']=True
    gp=review_generated_plan(store,gp['id'],request_id=req['id'],current_state=snapshot,provider=Critic(assessment))
    with pytest.raises(ValueError,match='direction conflict'):approve_plan_execution(store,gp['id'],current_state=snapshot,user_intent='Execution only')


def test_agent_planning_request_never_self_approves(store,setup_plan,assessment):
    a,pack,snapshot,options,req,path=setup_plan
    pending=request_planning(store,context_id=pack['id'],analysis_id=a['id'],origin='agent',model='test-model')
    provider=Planner(assessment)
    with pytest.raises(PermissionError):
        generate_plan(store,request_id=pending['id'],context_id=pack['id'],analysis_id=a['id'],current_state=snapshot,protocol_options=options,provider=provider)
    assert pending['status']=='pending' and provider.payload is None


def test_changed_context_question_does_not_reuse_approved_scope(store,setup_plan,assessment):
    a,pack,snapshot,options,req,path=setup_plan
    pack['question']='New research question outside the approved scope';store.put('round_context',pack)
    provider=Planner(assessment)
    with pytest.raises(ValueError,match='planning scope'):
        generate_plan(store,request_id=req['id'],context_id=pack['id'],analysis_id=a['id'],current_state=snapshot,protocol_options=options,provider=provider)
    assert provider.payload is None


def test_source_mutation_during_generation_rejects_draft(store,setup_plan,assessment):
    def change(output):
        e=store.get('evidence','E-fixture');e['text']='Changed while generating';store.put('evidence',e)
    gp=draft(store,setup_plan,assessment,change)
    assert gp['status']=='generation_failed' and not store.all('execution_approval')


def test_generated_plan_is_visible_in_cli_and_wiki(store,setup_plan,assessment,tmp_path,capsys):
    from research_knowledge.cli import main
    from research_knowledge.wiki import export_wiki
    gp=draft(store,setup_plan,assessment)
    assert main(['--data',str(store.root),'list','grounded_plan'])==0
    assert gp['id'] in capsys.readouterr().out
    export_wiki(store,tmp_path/'vault')
    page=(tmp_path/'vault'/'generated_plans'/(gp['id']+'.md')).read_text(encoding='utf-8')
    assert gp['context_id'] in page and gp['generation_task_id'] in page
    assert gp['id'] in (tmp_path/'vault'/'README.md').read_text(encoding='utf-8')


def test_execution_failure_is_archived_as_caution_not_measured_success(store,setup_plan,assessment,tmp_path):
    gp=draft(store,setup_plan,assessment);a,pack,snapshot,options,req,path=setup_plan
    gp=review_generated_plan(store,gp['id'],request_id=req['id'],current_state=snapshot,provider=Critic(assessment))
    approval=approve_plan_execution(store,gp['id'],current_state=snapshot,user_intent='Fixture user authorization')
    outside=tmp_path/'not_in_store.csv';outside.write_text('count\n1\n',encoding='utf-8')
    with pytest.raises(ValueError,match='independent copy'):execute_plan(store,approval['id'],current_state=snapshot,train_csv=outside)
    assert store.get('grounded_plan',gp['id'])['status']=='execution_failed'
    assert store.all('audit_result')==[]
    assert any(c['role']=='caution' and c['source_id']==gp['id'] for c in search_memory(store,'bike','execution_failed'))
