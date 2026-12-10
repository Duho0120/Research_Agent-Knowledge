"""Offline contracts, not evidence of scientific transfer or LLM judgement."""
from copy import deepcopy
import json
import pytest
from research_knowledge import axis_scope as ax, application_readiness as ar
from research_knowledge.synthesis import prepare_corpus, request_synthesis, synthesize, review_synthesis
from research_knowledge.synthesis_revisions import prepare_revision, request_revision, review_revision
from research_knowledge.round_memory import search_memory
from research_knowledge.insights import prepare_insight
from research_knowledge import experiment_plans as ep
from research_knowledge.autoplanning import bike_execution_adapter
from conftest import qualify_fixture_source
from test_synthesis import corpus, Model
from test_experiment_plans import Fake, approved

CASES=[
    {'id':'retrieval','target':'chunking','metric':'nDCG@10',
     'old':{'size':512,'overlap':0},'new':{'size':512,'overlap':64},
     'fixed':{'corpus':'frozen-v1','retriever':'fixed-v1','queries':'held-v1'},
     'source':'Synthetic source: overlapping chunks retain boundary context; assess retrieval ranking on fixed queries.',
     'limit':'Synthetic condition: document boundaries and index size constrain overlap comparisons.',
     'critique':'Account for index size while keeping retriever and queries fixed.'},
    {'id':'vision','target':'exposure_preprocessing','metric':'night_recall',
     'old':{'method':'identity'},'new':{'method':'fixed_gamma','gamma':0.8},
     'fixed':{'images':'frozen-scenes-v1','detector':'frozen-weights-v1','threshold':0.5},
     'source':'Synthetic source: fixed exposure normalization changes dark-region contrast; evaluate night recall.',
     'limit':'Synthetic condition: brightness transformations can amplify sensor noise; keep the detector fixed.',
     'critique':'Record noise risk and preserve detection threshold.'},
    {'id':'materials','target':'annealing_temperature','metric':'capacity_retention',
     'old':350,'new':375,
     'fixed':{'composition':'fixed-alloy-v1','hold_minutes':30,'cycling':'frozen-protocol-v1'},
     'source':'Synthetic source: annealing temperature changes microstructure; compare capacity retention under fixed cycling.',
     'limit':'Synthetic condition: composition and hold duration affect interpretation; no general optimum established.',
     'critique':'Do not attribute a temperature effect to changed composition or hold duration.'},
]


@pytest.mark.parametrize('case',CASES,ids=lambda c:c['id'])
def test_different_structures_survive_revision_and_discussion_without_task_leakage(store,corpus,case):
    old_c,unused,specs=corpus
    for row,text in zip(specs,[case['source'],case['limit']]):
        e=store.get('evidence',row['reading_roles']['overview'][0]);e['text']=text;store.put('evidence',e)
        qualify_fixture_source(store,row['paper_id'])
    elements=[{'id':case['target'],'description':'Synthetic declared target','value':case['old']}]
    elements += [{'id':k,'description':'Synthetic fixed control','value':v} for k,v in case['fixed'].items()]
    scope=ax.register(store,spec={'project_id':case['id'],'experiment_id':'synthetic-run','experiment_revision':'v1','baseline_revision':'b1',
      'provenance':'synthetic://not-a-real-experiment','current_axis':{'id':case['target'],'label':case['target'],'rationale':case['critique']},
      'search_mode':'support_current_axis','elements':elements,'allowed_targets':[case['target']],'fixed_elements':list(case['fixed'])})
    change={'target_element':case['target'],'reason':case['critique'],'proposed_state':{case['target']:case['new'],**case['fixed']}}
    ax.validate_change(scope,change)
    bad=deepcopy(change);bad['proposed_state'][next(iter(case['fixed']))]='drift'
    with pytest.raises(ValueError):ax.validate_change(scope,bad)
    ctx={'project_id':case['id'],'round_id':'synthetic-next','experiment_id':'synthetic-run',
         'question':case['critique'],'objective':'Evaluate '+case['metric'],'problem':'Source conditions need review',
         'constraints':['Synthetic contract only; no execution'],'axis_scope_id':scope['id'],'experiment_spec':{'metric':case['metric']}}
    c=prepare_corpus(store,context=ctx,papers=specs)
    req=request_synthesis(store,c['id'],origin='user',model='test-model',intent='Synthetic local scripted provider only')
    def propose(o,p):
        o['ideas'][0].update(title=case['target'],proposed_change=json.dumps(change,sort_keys=True),comparison=case['critique'])
    draft=synthesize(store,c['id'],request_id=req['id'],provider=Model(propose))
    def revise(o,p):o['idea_reviews'][0].update(verdict='revise',reason=case['critique'])
    base=review_synthesis(store,draft['id'],request_id=req['id'],provider=Model(revise))
    corrected=deepcopy(base['output']);corrected['ideas'][0]['transfer_conditions']=case['critique']
    packet=prepare_revision(store,base['id'],output=corrected,note=case['critique'])
    r=request_revision(store,packet['id'],origin='user',model='test-model',intent='Synthetic review only')
    reviewer=Model();done=review_revision(store,packet['id'],request_id=r['id'],provider=reviewer)
    assert done['status']=='reviewed_synthesis'
    call=reviewer.calls[0];payload=json.loads(call['content'][0]['text'])
    assert payload['experiment_context']==ctx
    assert payload['previous_review']['idea_reviews'][0]['reason']==case['critique']
    assert payload['revision_note']==case['critique']
    assert payload['papers'][0]['evidence'][0]['text']==case['source']
    for forbidden in ['blend space','temporal split','predictive contrast','researcher-chosen weight']:
        assert forbidden not in call['instructions']
    assert any(x['source_id']==done['id'] for x in search_memory(store,case['id'],case['target']))
    # Explicit bridge to a discussion packet. This is not automatic source
    # adoption: whole-context/deep-reading has NOT run in this fixture.
    paper_id=specs[0]['paper_id'];eid=specs[0]['reading_roles']['overview'][0]
    bundle=prepare_insight(store,paper_id=paper_id,context=ctx,evidence_ids=[eid])
    plan_packet=ep.prepare_packet(store,bundle['id'],observations=[{'id':'O1','statement':case['critique'],
      'provenance':'synthetic://observation','verification':'synthetic, not measured'}],proposal_options=[{
      'id':'controlled-option','description':case['critique'],'origin':'Discussion option linked to '+done['id']}],
      axis_scope_id=scope['id'],change_spec=change)
    fake=Fake()
    plan=ep.run_plan(store,plan_packet['id'],request_id=approved(store,plan_packet['id'],'experiment_plan_packet')['id'],provider=fake)
    assert plan['status']=='draft_for_independent_review'
    assert plan['output']['experiment_plan']['metric']==case['metric']
    rp=ep.review_packet(store,plan['id'])
    review=ep.run_plan(store,rp['id'],request_id=approved(store,rp['id'],'experiment_plan_review_packet')['id'],provider=fake)
    assert review['status']=='completed_discussion_review'
    for call in fake.calls:
        p=json.loads(call['content'][0]['text'])
        assert p['declared_element_change']==change
        assert p['axis_scope']['id']==scope['id']
        assert 'mixture against the best standalone' not in call['instructions']
    # Shallow source evidence cannot silently become paper-method adoption.
    bad=deepcopy(plan['output']);bad['paper_assessment']['decision']='direct_transfer'
    bad['experiment_plan'].update(motivation='paper',paper_role='method_source')
    with pytest.raises(ValueError):ep.validate_plan(bad,plan_packet,{eid:store.get('evidence',eid)})
    assert not store.all('execution_approval') and not store.all('audit_result')


@pytest.mark.parametrize('mode',[None,'single_change'])
def test_default_readiness_instructions_do_not_import_ensemble_requirements(mode):
    text=ar.instructions_for(mode)
    assert 'mixture' not in text and 'standalone' not in text and 'predictive-model' not in text


def test_ensemble_requirements_are_explicit_and_not_universal():
    text=ar.instructions_for('component_combination')
    assert 'predictive-model ensemble' in text and 'weaker standalone component can still help' in text
    assert ar.MODE_SCOPE['component_combination']=='predictive_model_ensemble_only'
    with pytest.raises(ValueError):ar.instructions_for('chemical-mixture')


@pytest.mark.parametrize('marker',[None,'unknown','image_classifier_v1'])
def test_bike_executor_never_selected_implicitly(marker):
    from research_knowledge.experiment import CANDIDATES,MODEL_CONFIG
    p={'purpose':'standalone_validation_audit','candidates':CANDIDATES,'fixed_model_config':MODEL_CONFIG}
    if marker is not None:p['execution_adapter']=marker
    with pytest.raises(ValueError,match='Bike-only'):bike_execution_adapter(p)


def test_bike_executor_requires_matching_declared_method():
    from research_knowledge.experiment import CANDIDATES,MODEL_CONFIG,BIKE_AUDIT_ADAPTER
    p={'purpose':'standalone_validation_audit','candidates':CANDIDATES,'fixed_model_config':MODEL_CONFIG,'execution_adapter':BIKE_AUDIT_ADAPTER}
    assert bike_execution_adapter(p)==BIKE_AUDIT_ADAPTER
    p['fixed_model_config']={'unrelated':'method'}
    with pytest.raises(ValueError,match='does not match'):bike_execution_adapter(p)


# Integration checks: block implicit dispatch before approval/claiming a run.
from test_autoplanning import setup_plan, draft
from test_planning import state, assessment
from test_critique import Critic
from research_knowledge.autoplanning import review_generated_plan, approve_plan_execution, execute_plan


def test_non_bike_plan_can_be_discussed_but_never_falls_into_bike_execution(store,setup_plan,assessment):
    a,pack,snapshot,options,req,path=setup_plan
    options['fixed']={'purpose':'controlled_comparison','metric':'nDCG@10','method':{'chunk_overlap':64}}
    gp=draft(store,setup_plan,assessment)
    gp=review_generated_plan(store,gp['id'],request_id=req['id'],current_state=snapshot,provider=Critic(assessment))
    assert gp['status']=='reviewed_candidate_pending_execution_approval'
    with pytest.raises(ValueError,match='Bike-only'):approve_plan_execution(store,gp['id'],current_state=snapshot,user_intent='Synthetic user action')
    assert not store.all('execution_approval') and not store.all('audit_result')


def test_legacy_approval_without_adapter_is_preserved_but_cannot_launch(store,setup_plan,assessment):
    a,pack,snapshot,options,req,path=setup_plan
    gp=draft(store,setup_plan,assessment)
    gp=review_generated_plan(store,gp['id'],request_id=req['id'],current_state=snapshot,provider=Critic(assessment))
    approval=approve_plan_execution(store,gp['id'],current_state=snapshot,user_intent='Synthetic explicit adapter permission')
    approval.pop('execution_adapter');store.put('execution_approval',approval)
    with pytest.raises(ValueError,match='Approval lacks'):execute_plan(store,approval['id'],current_state=snapshot,train_csv=path)
    assert store.get('execution_approval',approval['id'])==approval
    assert not store.all('audit_protocol') and not store.all('audit_result')


def test_unrelated_audit_export_preserves_its_metric_without_bike_columns(store,tmp_path):
    from research_knowledge.wiki import export_wiki
    record={'id':'A-retrieval','status':'completed','protocol_id':'custom-protocol',
            'fold_results':[{'name':'query-set','metric':'nDCG@10','value':0.72}],
            'scope_limits':['Synthetic contract; no actual retrieval measurement']}
    store.put('audit_result',record)
    export_wiki(store,tmp_path/'vault')
    text=(tmp_path/'vault/audits/A-retrieval.md').read_text(encoding='utf-8')
    assert 'nDCG@10' in text and 'RMSLE' not in text and '월말' not in text


def test_adapter_metadata_cannot_reset_completed_scientific_comparison(store):
    from research_knowledge.autoplanning import already_completed,protocol_identity
    old={'purpose':'standalone_validation_audit','metric':'synthetic_metric','method':{'fixed':'v1'}}
    marked={**old,'execution_adapter':'bike_temporal_weight_audit_v1'}
    assert protocol_identity(old)==protocol_identity(marked)
    store.put('audit_protocol',{'id':'old','spec':old})
    store.put('audit_result',{'id':'done','protocol_id':'old','status':'completed'})
    assert already_completed(store,marked)
    changed={**marked,'method':{'fixed':'v2'}}
    assert not already_completed(store,changed)
