from copy import deepcopy
import json,re
import pytest
from research_knowledge import experiment_plans as ep
from research_knowledge.plan_memory import plan_view,archive_plan,record_outcome
from research_knowledge.round_memory import prepare_round_context,validate_round_context,search_memory
from research_knowledge.wiki import export_wiki
from research_knowledge.cli import main
from research_knowledge.store import Store,dump
from test_experiment_plans import setup,approved,Fake


def draft(store,seeded,metric='custom_metric'):
    p,e=setup(store,seeded,metric)
    req=approved(store,p['id'],'experiment_plan_packet')
    return ep.run_plan(store,p['id'],request_id=req['id'],provider=Fake()),p,e


def review(store,plan,verdict='keep',fail=False):
    packet=ep.review_packet(store,plan['id'])
    req=approved(store,packet['id'],'experiment_plan_review_packet')
    def mutate(o):
        o['verdict']=verdict
        if fail:o['citations'][0]['quote']='This nonexistent quote must fail validation.'
        elif verdict!='keep':o['issues']=[{'severity':'blocking','description':'Missing condition in synthetic review'}]
    return ep.run_plan(store,packet['id'],request_id=req['id'],provider=Fake(mutate))


def context(store):
    return prepare_round_context(store,project_id='arbitrary-project',round_id='new-round',question='control supplied baseline',constraints=['No execution'])


def test_draft_kept_as_unreviewed_caution_and_review_refreshes_context(store,seeded):
    p,packet,e=draft(store,seeded)
    old=context(store)
    assert old['hits'] and all(c['role']=='caution' for c in old['hits'])
    assert plan_view(store,p['id'])['reuse_status']=='unreviewed'
    r=review(store,p)
    assert not validate_round_context(store,old['id'])['sources_current']
    new=context(store)
    assert any(c['role']=='plan_decision' for c in new['hits'])
    assert any(c['source_id']==r['id'] for c in new['project_cautions'])
    assert new['supporting_evidence'] and not new['execution_authority'] and new['new_provider_calls']==0
    assert all(c['role']!='experimental_observation' for c in new['hits'])


@pytest.mark.parametrize('verdict',['revise','hold','reject'])
def test_non_keep_never_becomes_positive_candidate(store,seeded,verdict):
    p,packet,e=draft(store,seeded);r=review(store,p,verdict)
    hits=search_memory(store,'arbitrary-project','control')
    assert hits and all(c['role']=='caution' for c in hits)
    assert any(verdict in c['text'] for c in hits)
    assert plan_view(store,p['id'])['reuse_status']==verdict


def test_conflicting_reviews_and_failed_review_do_not_leave_positive_plan(store,seeded):
    p,packet,e=draft(store,seeded);review(store,p)
    c=context(store);assert any(x['role']=='plan_decision' for x in c['hits'])
    review(store,p,'hold')
    assert plan_view(store,p['id'])['reuse_status']=='conflicting_reviews'
    assert not any(x['role']=='plan_decision' for x in context(store)['hits'])
    assert not validate_round_context(store,c['id'])['sources_current']


def test_failed_review_is_not_indexed_and_removes_prior_candidate_status(store,seeded):
    p,packet,e=draft(store,seeded);review(store,p)
    old=context(store);r=review(store,p,fail=True)
    assert r['status']=='review_failed'
    fresh=context(store)
    assert not any(c['source_id']==r['id'] for c in fresh['hits']+fresh['project_cautions'])
    assert not any(c['role']=='plan_decision' for c in fresh['hits'])
    assert not validate_round_context(store,old['id'])['sources_current']


@pytest.mark.parametrize('change',['source','packet','plan','review','task','review_packet','paper'])
def test_changed_dependencies_invalidate_retrieval_and_old_context(store,seeded,change):
    p,packet,e=draft(store,seeded);r=review(store,p);old=context(store)
    if change=='source':
        e['text']='Corrected source';store.put('evidence',e)
    elif change=='packet':
        packet['observations'][0]['statement']='Changed observation';store.put('experiment_plan_packet',packet)
    elif change=='plan':
        p['output']['experiment_plan']['proposed_change']='Changed draft';ep.seal(store,'experiment_plan',p)
    elif change=='review':
        r['output']['verdict']='reject';ep.seal(store,'experiment_plan_review',r)
    elif change=='task':
        t=store.get('task',p['generation_task_id']);t['status']='failed';store.put('task',t)
    elif change=='review_packet':
        rp=store.all('experiment_plan_review_packet')[0];rp['plan_sha256']='different';ep.seal(store,'experiment_plan_review_packet',rp)
    else:
        paper=store.all('paper')[0];paper['sha256']='changed';store.put('paper',paper)
    assert not validate_round_context(store,old['id'])['sources_current']
    assert not plan_view(store,p['id'])['sources_current']
    assert search_memory(store,'arbitrary-project','control')==[]


def test_failed_generation_not_archived_and_project_isolation(store,seeded):
    packet,e=setup(store,seeded);req=approved(store,packet['id'],'experiment_plan_packet')
    p=ep.run_plan(store,packet['id'],request_id=req['id'],provider=Fake(lambda o:o['paper_assessment']['citations'][0].update(quote='Invented quotation must fail.')))
    assert p['status']=='generation_failed'
    assert not store.all('knowledge_binding')
    with pytest.raises(ValueError):archive_plan(store,p['id'])
    assert search_memory(store,'unrelated-project','control')==[]


@pytest.mark.parametrize('metric',['RMSLE','night_recall','nDCG','capacity_retention'])
def test_other_topics_preserve_own_metric_and_reference_roles(store,seeded,metric):
    p,packet,e=draft(store,seeded,metric);review(store,p)
    c=context(store)
    assert any(metric in h['text'] for h in c['hits'])
    assert all(h['metadata'].get('empirical_effect')!='measured' for h in c['hits'])
    assert not store.all('audit_result') and not store.all('execution_approval')


def test_not_run_survives_reopen_without_becoming_measurement(store,seeded):
    p,packet,e=draft(store,seeded);review(store,p)
    o=record_outcome(store,p['id'],status='not_run',note='Waiting for review',metrics={},conditions={},provenance='trusted local report')
    c=context(Store(store.root))
    assert any(x['source_id']==o['id'] for x in c['project_cautions'])
    assert not c['project_observations']
    with pytest.raises(ValueError):record_outcome(store,p['id'],status='not_run',note='not executed',metrics={'score':1},conditions={},provenance='fixture')


def test_reported_results_keep_provenance_and_missing_is_not_zero(store,seeded):
    p,packet,e=draft(store,seeded)
    args=dict(status='user_reported_completed',note='Synthetic caller report',metrics={'custom_metric':.7},conditions={'split':'synthetic fixed split'},provenance='synthetic://test-only')
    o=record_outcome(store,p['id'],**args);c=context(store)
    assert c['project_observations'][0]['metadata']['verification']=='user_reported_not_independently_verified'
    assert not store.all('audit_result')
    for mutation in ({'metrics':{}},{'conditions':{}},{'metrics':{'custom_metric':float('nan')}}):
        with pytest.raises(ValueError):record_outcome(store,p['id'],**dict(args,**mutation))


def test_wiki_links_user_notes_and_stale_export(store,seeded,tmp_path):
    p,packet,e=draft(store,seeded);r=review(store,p)
    o=record_outcome(store,p['id'],status='not_run',note='Not executed',metrics={},conditions={},provenance='fixture')
    c=context(store);vault=tmp_path/'vault';export_wiki(store,vault)
    note=vault/'user_notes'/'my-note.md';note.write_text('Keep this',encoding='utf-8')
    for file in vault.rglob('*.md'):
        for target in re.findall(r'\[\[([^\]]+)\]\]',file.read_text(encoding='utf-8')):assert (vault/(target+'.md')).exists(),target
    page=vault/'discussion_plans'/(p['id']+'.md')
    assert 'applicability_guard' in page.read_text(encoding='utf-8')
    e['text']='Changed original';store.put('evidence',e);export_wiki(store,vault)
    assert 'needs_recheck' in page.read_text(encoding='utf-8')
    assert p['output']['experiment_plan']['proposed_change'] not in page.read_text(encoding='utf-8')
    assert note.read_text(encoding='utf-8')=='Keep this'
    assert 'False' in (vault/'rounds'/(c['id']+'.md')).read_text(encoding='utf-8')


def test_cli_offline_prepare_pending_show_archive_and_not_run(store,seeded,tmp_path,capsys):
    p,packet,e=draft(store,seeded);review(store,p)
    args=['--data',str(store.root)]
    assert main(args+['discussion-show',p['id'],'--format','json'])==0
    assert json.loads(capsys.readouterr().out)['reuse_status']=='keep'
    assert main(args+['discussion-archive',p['id']])==0;capsys.readouterr()
    report=tmp_path/'report.json';report.write_text(dump(dict(status='not_run',note='Not executed',metrics={},conditions={},provenance='fixture')),encoding='utf-8')
    assert main(args+['discussion-outcome',p['id'],'--report',str(report)])==0;capsys.readouterr()
    ob=tmp_path/'observations.json';options=tmp_path/'options.json'
    ob.write_text(dump(packet['observations']),encoding='utf-8');options.write_text('[]',encoding='utf-8')
    assert main(args+['discussion-prepare',packet['bundle_id'],'--observations',str(ob),'--options',str(options)])==0
    frozen=json.loads(capsys.readouterr().out)
    assert main(args+['discussion-request',frozen['id'],'--kind','experiment_plan_packet','--model','test-model'])==0
    request=json.loads(capsys.readouterr().out)
    assert request['status']=='pending' and request['usage']['calls']==0
    assert not store.all('execution_approval')


def test_missing_review_request_fails_closed_without_crashing_index(store,seeded):
    p,packet,e=draft(store,seeded);r=review(store,p);old=context(store)
    t=store.get('task',r['review_task_id'])
    with store.connect() as db:db.execute("DELETE FROM records WHERE kind='request' AND id=?",(t['request_id'],))
    assert search_memory(store,'arbitrary-project','control')==[]
    assert not validate_round_context(store,old['id'])['sources_current']


def test_history_remains_context_in_question_led_need_packet(store,seeded):
    from research_knowledge.questioning import prepare_questions
    from research_knowledge.need_workflow import prepare_need
    p,packet,e=draft(store,seeded);review(store,p)
    record_outcome(store,p['id'],status='not_run',note='Not executed',metrics={},conditions={},provenance='fixture')
    snapshot={'project_id':'arbitrary-project','experiment_id':'next','round_id':'new','objective':'Assess control',
      'success_criterion':'Conditions clearly understood','current_axis':'Explicitly unknown','provenance':'synthetic fixture',
      'constraints':['No execution'],'observations':[],
      'gaps':[{'id':'G','kind':'knowledge','unknown':'Source method conditions','decision':'Assess applicability','why_now':'Need a candidate',
      'observation_ids':[],'alternatives':['Keep baseline'],'required_context':[]}]}
    q=prepare_questions(store,snapshot)
    need=prepare_need(store,questions_id=q['id'],question_id='Q-G',snapshot=snapshot,query='control baseline',required_aspects=['conditions'])
    assert need['sources'] and all(s['kind']=='paper_evidence' for s in need['sources'])
    assert any(h['source_kind']=='experiment_plan' for h in need['historical_context'])
    assert any(h['source_kind']=='experiment_plan_outcome' for h in need['historical_context'])
    assert need['status']=='awaiting_sufficiency_assessment' and need['provider_calls']==0
