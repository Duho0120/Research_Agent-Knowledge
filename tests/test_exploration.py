"""Synthetic lifecycle checks, not evidence of model quality or scientific benefit."""
from copy import deepcopy
import json
import pytest
from test_synthesis import corpus, Model
from conftest import qualify_fixture_source
from research_knowledge import exploration as ex
from research_knowledge.synthesis import synthesize, review_synthesis
from research_knowledge.round_memory import search_memory, prepare_round_context, validate_round_context
from research_knowledge.wiki import export_wiki


@pytest.fixture
def reviewed(store, corpus):
    c, req, specs = corpus
    qualify_fixture_source(store, specs[1]['paper_id'])
    r = synthesize(store, c['id'], request_id=req['id'], provider=Model())
    return review_synthesis(store, r['id'], request_id=req['id'], provider=Model())


def policy(direction='min'):
    return {'primary': {'metric':'objective', 'unit':'fixture units', 'reference':1.0, 'direction':direction,
            'reference_provenance':'Synthetic best reference under the exact same protocol',
            'min_gain':0.05, 'reject_regression':0.20, 'promising_regression':0.02},
        'guardrails':[{'metric':'cost', 'unit':'fixture cost', 'reference':10.0, 'direction':'min',
            'reference_provenance':'Synthetic cost reference', 'max_regression':2.0}],
        'promising_signals':[{'metric':'stability', 'unit':'fixture score', 'reference':0.5, 'direction':'max',
            'reference_provenance':'Synthetic stability reference', 'min_gain':0.10}],
        'rationale':'Synthetic task-specific criteria fixed before observing the candidate'}


CONDITIONS = {'data_revision':'synthetic-data-v1', 'evaluation_revision':'synthetic-split-v1',
    'baseline_revision':'synthetic-model-v1', 'fixed_protocol':'Same training budget, held-out evaluation and seed set'}
VALUE = {x:'Explicit synthetic review input, not an LLM judgement' for x in
         ('problem_connection','information_gain','prior_attempts','cost_and_feasibility','risk_and_stop')}


def family(store, reviewed, **kwargs):
    values = dict(synthesis_id=reviewed['id'], idea_id='I-1', family_key='shared-mechanism',
        policy=policy(), conditions=CONDITIONS, trial_value=VALUE)
    values.update(kwargs)
    from research_knowledge import application_readiness as ar
    proof=store.root/'synthetic-readiness.json'
    if not proof.exists():proof.write_text(json.dumps({'baseline_ready':True}),encoding='utf-8')
    e=store.get('evidence','E-fixture')
    readiness=ar.create(store,project_id=reviewed['project_id'],experiment_mode='single_change',conditions=values['conditions'],
        condition_map=[{'id':'source-scope','source_condition':'Synthetic fixed-evaluation requirement','local_condition':'Synthetic baseline ready',
          'status':'matched','reason':'Explicit synthetic test declaration, not semantic evidence','next_action':'No physical experiment in fixture',
          'citation':{'evidence_id':e['id'],'quote':e['text']},'local_ref':{'path':str(proof),'pointer':'/baseline_ready'},'expected_local_value':True}])
    from conftest import explicit_axis_scope
    axis=explicit_axis_scope(store,reviewed['project_id'],baseline=values['conditions']['baseline_revision'])
    values.update(experiment_mode='single_change',readiness_id=readiness['id'],axis_scope_id=axis['id'])
    return ex.create_family(store, **values)


def start(store, r, i=1):
    prior = r['attempts'][-1] if r['attempts'] else None
    r = ex.propose_attempt(store, r['id'], change=f'Controlled fixture change {i}', hypothesis='Synthetic testable mechanism',
        reason='Synthetic informative contrast',change_spec={'target_element':'candidate','proposed_state':{'candidate':f'change-{i}','data':'fixed'},'reason':'Synthetic controlled change'}, prior_attempt_id=prior['id'] if prior else None,
        diagnostic={'observation':prior['result']['evaluation']['decision'], 'cause_hypothesis':'Synthetic possible cause',
            'why_this_change':'Distinguish the possible cause', 'falsifier':'No change in declared signal'} if prior else None)
    return ex.review_attempt(store,r['id'],attempt_id=r['attempts'][-1]['id'],decision='approve',note='Synthetic trusted-review fixture')


def finish(store,r,objective=1.01,cost=10.0,stability=0.5,valid=True,**kwargs):
    values = dict(attempt_id=r['attempts'][-1]['id'], metrics={'objective':objective,'cost':cost,'stability':stability},
        conditions=CONDITIONS, implementation_valid=valid, provenance='Explicit synthetic lifecycle test',
        observations=['Synthetic measured values only'],limitations=['No actual model trained'],
        data_nature='synthetic_test',usage_ids=[],artifact_paths=[])
    values.update(kwargs)
    return ex.record_result(store,r['id'],**values)


def test_first_plus_three_then_archive_and_retrieve(store,reviewed,tmp_path):
    r=family(store,reviewed)
    for i in range(1,5):
        r=finish(store,start(store,r,i))
        assert r['attempts'][-1]['result']['evaluation']['decision']=='promising'
        assert r['status']==('followup_available' if i<4 else 'archived')
    assert ex.view(store,r['id'])['remaining_attempts']==0
    with pytest.raises(ValueError):start(store,r,5)
    r=ex.conclude(store,r['id'],observation='Four synthetic comparisons stayed near reference',
        cause_hypothesis='Unknown; possibly wrong transfer condition',unresolved=['Need evidence for this condition'],
        reactivation_conditions=['New source evidence or genuinely changed protocol, with a new review'])
    assert not r['lessons']['paper_globally_rejected']
    cards=search_memory(store,r['project_id'],'shared mechanism')
    assert any(x['source_id']==r['id'] and 'reactivation_conditions' in x['text'] for x in cards)
    context=prepare_round_context(store,project_id=r['project_id'],round_id='next',question='shared mechanism',constraints=[])
    assert any(x['source_id']==r['id'] for x in context['hits'])
    assert validate_round_context(store,context['id'])['sources_current']
    export_wiki(store,tmp_path/'vault')
    note=(tmp_path/'vault'/'explorations'/(r['id']+'.md')).read_text(encoding='utf-8')
    assert '시도 4' in note and '가설' in note and 'syntheses/' in note
    assert 'explorations/' in (tmp_path/'vault'/'README.md').read_text(encoding='utf-8')


@pytest.mark.parametrize('values,decision,status',[
    ({'objective':1.30},'rejected','rejected'),
    ({'objective':0.90,'cost':13},'rejected','rejected'),
    ({'objective':0.90},'improvement_candidate','improvement_candidate'),
    ({'objective':1.10},'no_signal','archived'),
    ({'objective':1.10,'stability':0.70},'promising','followup_available'),
    ({'objective':0.90,'valid':False},'inconclusive','stopped'),
])
def test_result_branches(store,reviewed,values,decision,status):
    r=finish(store,start(store,family(store,reviewed)),**values)
    assert r['status']==status and r['attempts'][0]['result']['evaluation']['decision']==decision
    assert not r['execution_authority'] and not r['original_integration_permitted']
    assert r['attempts'][0]['result']['usage_coverage']=='not_reported_not_zero'


@pytest.mark.parametrize('direction,metrics,decision',[
    ('min',{'objective':.90,'cost':10,'stability':.5},'improvement_candidate'),
    ('max',{'objective':1.10,'cost':10,'stability':.5},'improvement_candidate'),
    ('max',{'objective':.70,'cost':10,'stability':.9},'rejected'),
])
def test_metric_direction_not_subject_specific(direction,metrics,decision):
    assert ex.evaluate(policy(direction),metrics,implementation_valid=True)['decision']==decision


@pytest.mark.parametrize('subject',['tabular_prediction','image_classification','retrieval_citations'])
def test_subject_neutral_identical_contract(store,reviewed,subject):
    r=family(store,reviewed,family_key=subject)
    r=finish(store,start(store,r))
    assert r['status']=='followup_available'


def test_no_result_before_review_and_no_duplicate_result(store,reviewed):
    r=family(store,reviewed)
    r=ex.propose_attempt(store,r['id'],change='One change',hypothesis='One hypothesis',reason='An informative comparison',change_spec={'target_element':'candidate','proposed_state':{'candidate':'one-change','data':'fixed'},'reason':'Synthetic'})
    with pytest.raises(ValueError):finish(store,r)
    r=ex.review_attempt(store,r['id'],attempt_id=r['attempts'][-1]['id'],decision='approve',note='Fixture approval')
    r=finish(store,r)
    with pytest.raises(ValueError):finish(store,r)


def test_followup_requires_observation_and_changed_action(store,reviewed):
    r=finish(store,start(store,family(store,reviewed)))
    base={'change':'Next change','hypothesis':'Possible mechanism','reason':'Informative',
          'prior_attempt_id':r['attempts'][-1]['id']}
    with pytest.raises(ValueError):ex.propose_attempt(store,r['id'],**base)
    diagnostic={'observation':'invented previous result','cause_hypothesis':'Unknown','why_this_change':'Test','falsifier':'No gain'}
    with pytest.raises(ValueError):ex.propose_attempt(store,r['id'],diagnostic=diagnostic,**base)
    diagnostic['observation']='promising'
    base['change']=r['attempts'][-1]['change']
    with pytest.raises(ValueError):ex.propose_attempt(store,r['id'],diagnostic=diagnostic,**base)


@pytest.mark.parametrize('mutation',['nonfinite','missing_metric','extra_metric','changed_split','invalid_bool'])
def test_invalid_measurement_does_not_consume_result(store,reviewed,mutation):
    r=start(store,family(store,reviewed))
    kwargs={}
    if mutation=='nonfinite':kwargs['objective']=float('nan')
    if mutation=='missing_metric':kwargs['metrics']={'objective':1.0}
    if mutation=='extra_metric':kwargs['metrics']={'objective':1.0,'cost':10,'stability':.5,'new_metric':3}
    if mutation=='changed_split':kwargs['conditions']=dict(CONDITIONS,evaluation_revision='new-split')
    if mutation=='invalid_bool':kwargs['implementation_valid']='true'
    with pytest.raises(ValueError):finish(store,r,**kwargs)
    assert ex.view(store,r['id'])['record']==r


def test_duplicate_family_cannot_reset_budget(store,reviewed):
    family(store,reviewed)
    with pytest.raises(ValueError):family(store,reviewed,family_key='  SHARED-mechanism  ')


def test_unkept_or_changed_synthesis_cannot_start(store,reviewed):
    reviewed['review_output']['idea_reviews'][0]['verdict']='reject'
    store.put('paper_synthesis',reviewed)
    with pytest.raises(ValueError):family(store,reviewed)


def test_changed_sources_preserve_history_but_block_next_trial(store,reviewed):
    r=finish(store,start(store,family(store,reviewed)))
    e=store.get('evidence','E-fixture');e['text']+=' updated';store.put('evidence',e)
    assert not ex.view(store,r['id'])['sources_current']
    with pytest.raises(ValueError):start(store,r,2)
    assert ex.memory_projection(store,r['id'])['attempts'][0]['result']['evaluation']['decision']=='promising'


def test_artifact_required_for_reported_real_and_hashed(store,reviewed,tmp_path):
    r=start(store,family(store,reviewed))
    with pytest.raises(ValueError):finish(store,r,data_nature='reported_real_experiment')
    path=tmp_path/'result.json';path.write_text('{"synthetic":true}',encoding='utf-8')
    r=finish(store,r,artifact_paths=[str(path)])
    assert r['attempts'][0]['result']['artifacts'][0]['sha256']
    assert r['attempts'][0]['result']['data_nature']=='synthetic_test'


def test_early_stop_and_no_reopening(store,reviewed):
    r=finish(store,start(store,family(store,reviewed)))
    r=ex.conclude(store,r['id'],observation='Near best, but no useful next contrast',cause_hypothesis='Unknown',
        unresolved=['Which assumption failed?'],reactivation_conditions=['New source condition or missing alternative'])
    assert r['status']=='stopped'
    with pytest.raises(ValueError):start(store,r,2)
    with pytest.raises(ValueError):ex.conclude(store,r['id'],observation='Rewrite',cause_hypothesis='Unknown',
        unresolved=['Unknown'],reactivation_conditions=['Unknown'])


def test_concurrent_stale_update_rejected(store,reviewed):
    old=family(store,reviewed)
    start(store,old)
    with pytest.raises(ValueError):ex._commit(store,old,dict(old,status='archived'))


def test_search_brief_is_project_scoped_and_new_history_invalidates_round(store,reviewed):
    r=family(store,reviewed)
    context=prepare_round_context(store,project_id=r['project_id'],round_id='next',question='shared mechanism',constraints=[])
    finish(store,start(store,r))
    assert not validate_round_context(store,context['id'])['sources_current']
    assert ex.search_brief(store,r['project_id'],'shared mechanism')['hits']
    assert not ex.search_brief(store,'another-project','shared mechanism')['hits']


def test_usage_cannot_be_borrowed_from_unrelated_task(store,reviewed):
    r=start(store,family(store,reviewed))
    u=store.all('usage')[0]
    with pytest.raises(ValueError):finish(store,r,usage_ids=[u['id']])


def test_trusted_user_can_reject_a_concrete_proposal(store,reviewed):
    r=family(store,reviewed)
    r=ex.propose_attempt(store,r['id'],change='One change',hypothesis='Testable hypothesis',reason='Informative comparison',change_spec={'target_element':'candidate','proposed_state':{'candidate':'one-change','data':'fixed'},'reason':'Synthetic'})
    r=ex.review_attempt(store,r['id'],attempt_id=r['attempts'][-1]['id'],decision='reject',note='Too expensive for expected insight')
    assert r['status']=='stopped'
    with pytest.raises(ValueError):finish(store,r)


def test_threshold_boundaries_use_decimal_values():
    p=policy()
    assert ex.evaluate(p,{'objective':.95,'cost':12,'stability':.6},implementation_valid=True)['decision']=='improvement_candidate'
    assert ex.evaluate(p,{'objective':1.02,'cost':12,'stability':.5},implementation_valid=True)['decision']=='promising'
    assert ex.evaluate(p,{'objective':1.20,'cost':12,'stability':.5},implementation_valid=True)['decision']=='no_signal'


def test_query_history_bound_and_permission_packet_staleness(store,reviewed):
    from research_knowledge import search_workflow as sw
    from test_search_workflow import assessment
    r=family(store,reviewed)
    assert ex.query_history(store,r['project_id'],'shared mechanism',max_bytes=1)['omitted_retrieved_records']==1
    a=assessment(r['project_id']);a['question']='shared mechanism'
    a['reading_value_context']['questions'][0]['question']=a['question']
    a['experiment_revision']='state-confirmed-v1';a['axis_scope_id']=r['axis_scope_id']
    w=sw.prepare(store,a,operation_id='synthetic-history',origin='user',intent='Synthetic exact frozen scope')
    packet=store.get('search_query_packet',w['packet_id'])
    assert packet['exploration_history']['selected_history'][0]['source_id']==r['id']
    finish(store,start(store,r))
    with pytest.raises(ValueError,match='history changed'):sw._request(store,w,packet)


def test_cli_show_uses_real_stored_record(store,reviewed,capsys):
    from research_knowledge.cli import main
    r=family(store,reviewed)
    assert main(['--data',str(store.root),'exploration-show',r['id']])==0
    o=json.loads(capsys.readouterr().out)
    assert o['record']['id']==r['id'] and not o['automated_executor_implemented']
    assert main(['--data',str(store.root),'exploration-show',r['id'],'--format','markdown'])==0
    assert '논문 아이디어 탐색' in capsys.readouterr().out
