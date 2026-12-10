from copy import deepcopy
import json
import pytest
from research_knowledge import application_readiness as ar
from research_knowledge import exploration as ex
from test_exploration import reviewed,family,start,finish,CONDITIONS,VALUE,policy
from test_synthesis import corpus

COMPARISON={k:True for k in ['baseline_alone','components_alone','mixture_vs_best_component','same_evaluation','no_confirmation_tuning']}


def spec(store,seeded,*,mode='component_combination',added=1.002,role='training_internal_validation',direction='min'):
    p,e,unused=seeded
    path=store.root/'measurements.json'
    context={'data_revision':CONDITIONS['data_revision'],'evaluation_revision':'inner-v1','features_revision':'features-v1',
      'target':'synthetic-target','metric':'objective','evaluation_role':role}
    payload={'context':context,'baseline':1.0,'component':added,'local_ready':True}
    path.write_text(json.dumps(payload),encoding='utf-8')
    ref=lambda pointer:{'path':str(path),'pointer':pointer}
    quality={'baseline_id':'baseline','metric':'objective','direction':direction,'max_regression':.005,
       'measurements':[{'id':name,'metric_ref':ref('/'+name),'context_ref':ref('/context')} for name in ['baseline','component']]}
    mapping=[{'id':'scope','source_condition':'Synthetic source assumption','local_condition':'Synthetic local declaration',
        'status':'matched','reason':'Synthetic evidence test, not scientific equivalence','next_action':'Proceed only to separate approved action',
        'citation':{'evidence_id':e['id'],'quote':e['text']},'local_ref':ref('/local_ready'),'expected_local_value':True}]
    return {'project_id':'generic-project','experiment_mode':mode,'conditions':CONDITIONS,'condition_map':mapping,
       'quality':quality if mode=='component_combination' else None,'comparison':COMPARISON if mode=='component_combination' else None},path


@pytest.mark.parametrize('added,status',[(1.002,'ready_for_application'),(1.006,'needs_preflight_diagnostics'),(1.005,'ready_for_application')])
def test_declared_component_quality_boundary(store,seeded,added,status):
    args,path=spec(store,seeded,added=added);r=ar.create(store,**args)
    assert r['route']==status and not r['quality']['combination_benefit_established']


@pytest.mark.parametrize('domain',['image-task','text-retrieval','tabular-task'])
def test_same_contract_across_subjects(store,seeded,domain):
    args,path=spec(store,seeded,mode='single_change');args['project_id']=domain
    r=ar.create(store,**args);assert r['route']=='ready_for_application' and r['quality'] is None


def test_missing_quality_allows_diagnostic_not_application(store,seeded):
    args,path=spec(store,seeded);args['quality']=None
    r=ar.create(store,**args)
    ar.gate(store,r['id'],stage='diagnostic')
    with pytest.raises(ValueError):ar.gate(store,r['id'],stage='application')


@pytest.mark.parametrize('status',['unknown','unmet'])
def test_source_local_gaps_remain_explicit(store,seeded,status):
    args,path=spec(store,seeded);args['condition_map'][0]['status']=status
    r=ar.create(store,**args)
    assert r['unresolved_conditions']==['scope'] and r['route']=='needs_preflight_diagnostics'


@pytest.mark.parametrize('mutation',['source','artifact','wrong_expected','missing_pointer','mismatched_context','wrong_data','nonfinite','boolean','confirmation','training_fit'])
def test_bad_or_stale_evidence_rejected(store,seeded,mutation):
    args,path=spec(store,seeded)
    if mutation in {'source','artifact'}:
        r=ar.create(store,**args)
        if mutation=='artifact':path.write_text('{"changed":true}',encoding='utf-8')
        else:
            e=store.get('evidence','E-fixture');e['text']+=' changed';store.put('evidence',e)
        with pytest.raises(ValueError):ar.checked(store,r['id'])
        return
    if mutation=='wrong_expected':args['condition_map'][0]['expected_local_value']=False
    if mutation=='missing_pointer':args['quality']['measurements'][0]['metric_ref']['pointer']='/missing'
    if mutation=='mismatched_context':
        data=json.loads(path.read_text());data['other_context']={**data['context'],'evaluation_revision':'another'};path.write_text(json.dumps(data))
        args['quality']['measurements'][1]['context_ref']['pointer']='/other_context'
    if mutation=='wrong_data':args['conditions']={**CONDITIONS,'data_revision':'different'}
    if mutation in {'nonfinite','boolean','confirmation','training_fit'}:
        data=json.loads(path.read_text())
        if mutation=='nonfinite':data['component']=float('nan')
        if mutation=='boolean':data['component']=True
        if mutation=='confirmation':data['context']['evaluation_role']='confirmation'
        if mutation=='training_fit':data['context']['evaluation_role']='training_fit'
        path.write_text(json.dumps(data))
    with pytest.raises(ValueError):ar.create(store,**args)


def test_all_component_comparisons_required_only_for_combinations(store,seeded):
    args,path=spec(store,seeded);args['comparison']={**COMPARISON,'components_alone':False}
    with pytest.raises(ValueError):ar.create(store,**args)
    args,path=spec(store,seeded,mode='single_change');ar.create(store,**args)


@pytest.mark.parametrize('components,mixed,direction,guard,status',[
    ({'baseline':1.,'new':.8},.9,'min',True,'baseline_gain_only_no_combination_advantage'),
    ({'baseline':1.,'new':.8},.7,'min',True,'combination_gain_candidate'),
    ({'baseline':1.,'new':1.2},1.1,'min',True,'no_combination_gain'),
    ({'baseline':1.,'new':1.2},1.1,'max',True,'baseline_gain_only_no_combination_advantage'),
    ({'baseline':1.,'new':1.2},1.3,'max',True,'combination_gain_candidate'),
    ({'baseline':1.,'new':.8},.7,'min',False,'guardrail_failed'),
])
def test_component_gain_is_not_ensemble_gain(components,mixed,direction,guard,status):
    r=ar.assess_combination(component_metrics=components,baseline_id='baseline',mixture_value=mixed,direction=direction,min_gain=.01,guardrails_passed=guard)
    assert r['status']==status and not r['combination_benefit_established']


def test_new_family_cannot_omit_readiness(store,reviewed):
    with pytest.raises(ValueError,match='readiness'):
        ex.create_family(store,synthesis_id=reviewed['id'],idea_id='I-1',family_key='unqualified',policy=policy(),conditions=CONDITIONS,trial_value=VALUE)


def test_combination_family_records_best_component_distinction(store,reviewed,seeded):
    args,path=spec(store,seeded,added=.8);r=ar.create(store,**args)
    from conftest import explicit_axis_scope
    axis=explicit_axis_scope(store,reviewed['project_id'])
    f=ex.create_family(store,axis_scope_id=axis['id'],synthesis_id=reviewed['id'],idea_id='I-1',family_key='explicit-combination',policy=policy(),conditions=CONDITIONS,
        trial_value=VALUE,experiment_mode='component_combination',readiness_id=r['id'])
    f=start(store,f)
    with pytest.raises(ValueError):finish(store,f,objective=.9)
    f=finish(store,f,objective=.9,combination_measurements={'component_metrics':{'baseline':1.,'new':.8},'baseline_id':'baseline'})
    result=f['attempts'][0]['result']
    assert result['evaluation']['decision']=='improvement_candidate'
    assert result['combination_assessment']['status']=='baseline_gain_only_no_combination_advantage'


def test_plan_packet_freezes_readiness_revision(store,seeded):
    from test_experiment_plans import setup
    from research_knowledge import experiment_plans as ep
    original,e=setup(store,seeded)
    args,path=spec(store,seeded,mode='single_change');args['project_id']=original['project_id']
    ready=ar.create(store,**args)
    packet=ep.prepare_packet(store,original['bundle_id'],observations=original['observations'],proposal_options=original['proposal_options'],readiness_id=ready['id'])
    ep.check_packet(store,packet['id'])
    path.write_text('{"changed":true}',encoding='utf-8')
    with pytest.raises(ValueError):ep.check_packet(store,packet['id'])


def test_unready_application_blocks_before_paid_planning(store,seeded):
    from test_experiment_plans import setup,Fake
    from research_knowledge import experiment_plans as ep
    original,e=setup(store,seeded)
    args,path=spec(store,seeded,added=1.2);args['project_id']=original['project_id']
    ready=ar.create(store,**args)
    packet=ep.prepare_packet(store,original['bundle_id'],observations=original['observations'],proposal_options=original['proposal_options'],readiness_id=ready['id'])
    req=ep.request_plan(store,packet['id'],kind='experiment_plan_packet',model='test-model',origin='user',intent='Synthetic planning scope')
    model=Fake()
    with pytest.raises(ValueError,match='prerequisite'):ep.run_plan(store,packet['id'],request_id=req['id'],provider=model)
    assert not model.calls


def test_deleted_artifact_does_not_break_project_retrieval(store,seeded):
    from research_knowledge.round_memory import search_memory
    args,path=spec(store,seeded)
    r=ar.create(store,**args)
    path.unlink()
    with pytest.raises(ValueError,match='missing'):ar.checked(store,r['id'])
    assert not any(c['source_id']==r['id'] for c in search_memory(store,args['project_id'],'component'))


def test_boolean_proof_is_not_numeric_one(store,seeded):
    args,path=spec(store,seeded,mode='single_change')
    args['condition_map'][0]['expected_local_value']=1
    with pytest.raises(ValueError):ar.create(store,**args)
