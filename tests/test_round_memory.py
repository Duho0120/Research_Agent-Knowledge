from copy import deepcopy
from pathlib import Path
from research_knowledge.round_memory import bind_knowledge,index_project,search_memory,prepare_round_context,validate_round_context
from research_knowledge.analysis import analyze
from research_knowledge.store import dump
from test_analysis import Provider


def observation(store,name='X-1',round_id='trial-032'):
    return store.put('experiment_memory',{'id':name,'experiment_id':round_id,'status':'recorded',
        'observation':'Temporal weighting rank differs across local validation and leaderboard RMSLE.',
        'metrics':{'local_rmsle':0.4,'submitted_rmsle':0.39},'conditions':{'split':'fixture_split','seed':42},
        'verification':'fixture_historical_snapshot_not_new_training','source_provenance':{'file':'fixture.json','sha256':'fixture'}})


def test_prior_round_observation_retrieved_without_generation_or_authority(store):
    o=observation(store);bind_knowledge(store,'bike','experiment_memory',o['id'])
    pack=prepare_round_context(store,project_id='bike',round_id='next-round',question='가중치 검증 순위',constraints=['original agent unchanged'])
    assert pack['hits'] and pack['hits'][0]['source_round']=='trial-032'
    assert pack['generation_performed'] is False and pack['new_provider_calls']==0 and not pack['execution_authority']
    assert pack['hits'][0]['metadata']['verification']=='fixture_historical_snapshot_not_new_training'
    assert validate_round_context(store,pack['id'])['sources_current']


def test_projects_are_isolated_and_unbound_sources_are_absent(store):
    a=observation(store);b=observation(store,'X-2')
    bind_knowledge(store,'A','experiment_memory',a['id'])
    assert not search_memory(store,'B','weighting')
    hits=search_memory(store,'A','weighting')
    assert {h['source_id'] for h in hits}=={a['id']}
    assert all(h['source_id']!=b['id'] for h in hits)


def test_quarantined_output_not_a_supported_memory_source(store):
    import pytest
    store.put('provider_output',{'id':'Q','content':'secret invented breakthrough'})
    with pytest.raises(ValueError):bind_knowledge(store,'bike','provider_output','Q')
    assert search_memory(store,'bike','breakthrough')==[]


def test_changed_results_and_new_constraints_stale_context(store):
    o=observation(store);bind_knowledge(store,'bike','experiment_memory',o['id'])
    pack=prepare_round_context(store,project_id='bike',round_id='next',question='weighting',constraints=[])
    o['metrics']['local_rmsle']=.8;store.put('experiment_memory',o)
    assert not validate_round_context(store,pack['id'])['sources_current']
    updated=prepare_round_context(store,project_id='bike',round_id='next',question='weighting',constraints=[])
    d=store.put('review_disposition',{'id':'RD','status':'held','hold_reasons':['No learning before review'],'execution_permitted':False})
    bind_knowledge(store,'bike','review_disposition',d['id'])
    assert not validate_round_context(store,updated['id'])['sources_current']


def test_revoked_claim_and_failed_analysis_cannot_be_recalled(store,seeded,context):
    p,e,r=seeded
    a=analyze(store,p['id'],r['id'],context,provider=Provider(),use_external=True)
    bind_knowledge(store,'bike','analysis',a['id'])
    assert any(h['role']=='paper_claim' for h in search_memory(store,'bike','interpretation'))
    a['claims'][0]['review_status']='rejected';store.put('analysis',a)
    assert not any(h['role']=='paper_claim' for h in search_memory(store,'bike','interpretation'))
    a['status']='failed';store.put('analysis',a)
    assert search_memory(store,'bike','interpretation')==[]


def test_cautions_accompany_positive_search_and_no_hit_is_explicit(store):
    o=observation(store);bind_knowledge(store,'bike','experiment_memory',o['id'])
    d=store.put('review_disposition',{'id':'RD','status':'held','hold_reasons':['Missing source review'],'execution_permitted':False})
    bind_knowledge(store,'bike','review_disposition',d['id'])
    pack=prepare_round_context(store,project_id='bike',round_id='next',question='weighting',constraints=[])
    assert pack['project_cautions'] and 'Missing source review' in pack['project_cautions'][0]['text']
    empty=prepare_round_context(store,project_id='bike',round_id='empty',question='zzzzunrelatedqqq',constraints=[])
    assert empty['retrieval_state']=='no_matching_knowledge' and empty['project_cautions']


def test_search_injection_is_data_and_index_survives_reopen(store):
    from research_knowledge.store import Store
    o=observation(store);bind_knowledge(store,'bike','experiment_memory',o['id'])
    search_memory(store,'bike','"; DROP TABLE records; --')
    reopened=Store(store.root)
    assert search_memory(reopened,'bike','weighting')


def test_wiki_and_cli_export_next_round_context(store,tmp_path,capsys):
    from research_knowledge.cli import main
    from research_knowledge.wiki import export_wiki
    o=observation(store);bind_knowledge(store,'bike','experiment_memory',o['id'])
    constraints=tmp_path/'constraints.json';constraints.write_text(dump(['No integration']),encoding='utf-8')
    md=tmp_path/'round.md'
    assert main(['--data',str(store.root),'round-context','--project','bike','--round','next','--question','weighting','--constraints',str(constraints),'--output',str(md)])==0
    assert md.is_file() and 'trial-032' in md.read_text(encoding='utf-8')
    pack=store.all('round_context')[0]
    export_wiki(store,tmp_path/'vault')
    assert (tmp_path/'vault'/'rounds'/(pack['id']+'.md')).is_file()
    assert main(['--data',str(store.root),'round-context-check',pack['id']])==0


def test_context_has_original_evidence_and_source_edits_invalidate_it(store,seeded,context):
    p,e,r=seeded
    a=analyze(store,p['id'],r['id'],context,provider=Provider(),use_external=True)
    bind_knowledge(store,'bike','analysis',a['id'])
    pack=prepare_round_context(store,project_id='bike',round_id='next',question='interpretation',constraints=[])
    assert pack['supporting_evidence'][0]['text']==e['text']
    assert pack['supporting_paper_claims']
    e['text']='Source correction removed the old quotation entirely.';store.put('evidence',e)
    assert not validate_round_context(store,pack['id'])['sources_current']
    assert not any(c['role']=='paper_claim' for c in search_memory(store,'bike','interpretation'))

from test_planning import assessment, state


def test_retrieved_knowledge_attaches_to_plan_without_source_approval(store,seeded,context,assessment,state):
    import pytest
    from research_knowledge.planning import propose_plan
    p,e,r=seeded
    a=analyze(store,p['id'],r['id'],context,provider=Provider(),use_external=True)
    bind_knowledge(store,'bike','analysis',a['id'])
    pack=prepare_round_context(store,project_id='bike',round_id='next',question='interpretation',constraints=[])
    snapshot=dict(state,project_id='bike',round_id='next')
    assessment['decision']='hold'
    plan=propose_plan(store,a['hypotheses'][0],state_snapshot=snapshot,assessment=assessment,round_context_id=pack['id'])
    assert plan['round_context_id']==pack['id'] and plan['target_round_id']=='next'
    assert plan['retrieval_source_references'] and not plan['execution_ready']
    assessment['decision']='candidate'
    with pytest.raises(ValueError,match='Source-reviewed'):
        propose_plan(store,a['hypotheses'][0],state_snapshot=snapshot,assessment=assessment,round_context_id=pack['id'])
    assessment['decision']='hold';snapshot['project_id']='other'
    with pytest.raises(ValueError,match='project/round'):
        propose_plan(store,a['hypotheses'][0],state_snapshot=snapshot,assessment=assessment,round_context_id=pack['id'])

from test_planning import reviewed


def test_ready_plan_rechecks_prior_knowledge_after_approval(store,reviewed,state,assessment):
    from research_knowledge.planning import propose_plan,review_plan,ready_plans
    o=observation(store);bind_knowledge(store,'bike','experiment_memory',o['id'])
    pack=prepare_round_context(store,project_id='bike',round_id='next',question='weighting',constraints=[])
    snapshot=dict(state,project_id='bike',round_id='next')
    plan=propose_plan(store,reviewed['hypotheses'][0],state_snapshot=snapshot,assessment=assessment,round_context_id=pack['id'])
    review_plan(store,plan['id'],approve=True,note='Fixture approval',current_state=snapshot)
    assert ready_plans(store,current_state=snapshot)
    o['metrics']['local_rmsle']=.9;store.put('experiment_memory',o)
    assert ready_plans(store,current_state=snapshot)==[]


def test_completed_audit_is_recalled_as_scoped_observation_and_failure_is_not(store):
    row={'name':'proxy_fixture','scores':{'linear_ramp_0.6_1.4':{'rmsle':.4},'tail30_boost2':{'rmsle':.41}},'tail_minus_linear':.01}
    audit={'id':'AR-fixture','experiment_id':'previous-fixture-round','status':'completed','protocol_id':'AP-fixture',
           'protocol_sha256':'fixture','source_sha256':'fixture','fold_results':[row],
           'scope_limits':['Fixture: days16-19 are a proxy, not days20-end'],
           'verification':'computed_standalone_observations_not_global_method_claim'}
    store.put('audit_result',audit);bind_knowledge(store,'bike','audit_result',audit['id'])
    pack=prepare_round_context(store,project_id='bike',round_id='next',question='RMSLE proxy',constraints=[])
    assert any(c['source_id']=='AR-fixture' and c['role']=='experimental_observation' for c in pack['hits'])
    assert any('days16-19' in c['text'] for c in pack['project_cautions'])
    audit['status']='failed';store.put('audit_result',audit)
    assert search_memory(store,'bike','RMSLE proxy')==[]
    assert not validate_round_context(store,pack['id'])['sources_current']


def test_new_consistent_review_supersedes_historical_hold_only_for_same_protocol(store):
    store.put('task',{'id':'T-old','stage':'critical_review','status':'failed','analysis_id':'A','protocol_sha256':'same','created_at':'2026-01-01'})
    rd={'id':'RD','analysis_id':'A','source_task_id':'T-old','status':'held','created_at':'2026-01-02','hold_reasons':['old failure']}
    store.put('review_disposition',rd);bind_knowledge(store,'bike','review_disposition','RD')
    pack=prepare_round_context(store,project_id='bike',round_id='next',question='failure',constraints=[])
    task={'id':'T-new','stage':'critical_review','status':'completed','analysis_id':'A','protocol_sha256':'same','created_at':'2026-01-03',
          'output':{'assessment':{'decision':'candidate','conditions':'proxy only'},'standalone_audit_safe':True,'blocking_issues':[],'additional_reading_required':[]}}
    store.put('task',task);bind_knowledge(store,'bike','task','T-new')
    assert not validate_round_context(store,pack['id'])['sources_current']
    new=prepare_round_context(store,project_id='bike',round_id='next',question='candidate',constraints=[])
    assert 'T-new' in new['project_cautions'][0]['text']
    assert any(c['source_id']=='T-new' for c in new['hits'])
    assert store.get('review_disposition','RD')==rd
    assert new['execution_authority'] is False


def test_previous_observations_are_supplied_even_when_keywords_miss_them(store):
    o=observation(store);bind_knowledge(store,'bike','experiment_memory',o['id'])
    pack=prepare_round_context(store,project_id='bike',round_id='next',question='zzzzunmatchedqqq',constraints=[])
    assert pack['hits']==[] and pack['project_observations'][0]['source_id']==o['id']
    assert any(r['source_id']==o['id'] for r in pack['source_references'])


def test_long_lived_project_surfaces_only_the_most_recent_observations(store):
    from research_knowledge.round_memory import PROJECT_SCOPE_LIMIT
    for i in range(PROJECT_SCOPE_LIMIT+4):
        o=observation(store,name=f'X-{i}')
        bind_knowledge(store,'bike','experiment_memory',o['id'])
    pack=prepare_round_context(store,project_id='bike',round_id='next',question='zzzzunmatchedqqq',constraints=[])
    assert len(pack['project_observations'])==PROJECT_SCOPE_LIMIT
    surfaced=[c['source_id'] for c in pack['project_observations']]
    assert surfaced[0]==f'X-{PROJECT_SCOPE_LIMIT+3}'
    assert 'X-0' not in surfaced and 'X-1' not in surfaced


def test_a_requests_own_closing_summary_does_not_invalidate_its_own_context(store):
    pack=prepare_round_context(store,project_id='bike',round_id='PR-self',question='weighting',constraints=[])
    assert validate_round_context(store,pack['id'])['sources_current']
    # Simulate paper_service.report() binding this SAME request's own summary after the
    # context was already prepared (a real race observed in production).
    store.put('paper_request_summary',{'id':'PRS-PR-self','project_id':'bike','request_id':'PR-self',
        'question':'weighting','status':'failed','reason':'fixture','operation_id':'op','report':'r.md',
        'artifacts':{},'empirical_effect':'not_measured','execution_authority':False})
    bind_knowledge(store,'bike','paper_request_summary','PRS-PR-self')
    result=validate_round_context(store,pack['id'])
    assert result['sources_current'],result['issues']


def test_another_requests_summary_still_correctly_invalidates_a_stale_context(store):
    pack=prepare_round_context(store,project_id='bike',round_id='PR-this-one',question='weighting',constraints=[])
    assert validate_round_context(store,pack['id'])['sources_current']
    store.put('paper_request_summary',{'id':'PRS-PR-other-request','project_id':'bike','request_id':'PR-other-request',
        'question':'weighting','status':'completed','reason':'fixture','operation_id':'op','report':'r.md',
        'artifacts':{},'empirical_effect':'not_measured','execution_authority':False})
    bind_knowledge(store,'bike','paper_request_summary','PRS-PR-other-request')
    result=validate_round_context(store,pack['id'])
    assert not result['sources_current']
    assert any(i['reason']=='project_knowledge_added_changed_or_removed' for i in result['issues'])
