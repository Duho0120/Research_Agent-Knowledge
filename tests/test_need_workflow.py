from copy import deepcopy
import json
from pathlib import Path
import pytest
from research_knowledge import need_workflow as nw
from research_knowledge.questioning import prepare_questions
from research_knowledge.literature import register_literature
from research_knowledge.round_memory import prepare_round_context, validate_round_context, search_memory
from research_knowledge.approval import decide
from research_knowledge.store import dump


def scenario(domain='vision'):
    root=Path(__file__).resolve().parents[1]
    return json.loads((root/'examples'/'questioning'/(domain+'.json')).read_text(encoding='utf-8'))


def assessment(packet,status='missing'):
    citations=[{'source_id':packet['sources'][0]['id'],'quote':packet['sources'][0]['text']}] if status!='missing' else []
    return {'reason':'Fixture assessment, not an independent semantic verification','unresolved_conditions':[],
        'aspects':[{'aspect':a,'status':status,'reason':'Fixture required aspect','citations':deepcopy(citations)} for a in packet['required_aspects']]}


def review(packet,verdict='propose',action='retain'):
    return {'verdict':verdict,'axis_action':action,'target_axis':packet['snapshot']['current_axis'],
        'rationale':'Fixture decision under the explicitly supplied conditions',
        'proposed_change':'Compare one fixture candidate on the fixed evaluation samples' if verdict=='propose' else '',
        'conditions':'Same dataset and paired evaluation samples','differences':'Paper and experiment are different tasks',
        'comparison':'Current baseline and candidate on identical samples','success_if':'Paired benefit without constraint regression',
        'reject_if':'No paired benefit','return_condition':'Keep prior baseline if unsupported',
        'repeat_rationale':'','remaining_unknowns':[],
        'alternatives':{'keep_existing':'Keep the existing axis','simpler_option':'Use one simpler controlled change','no_change':'Continue the existing plan'},
        'citations':[{'source_id':packet['sources'][0]['id'],'quote':packet['sources'][0]['text']}] if packet['sources'] else []}


def prepare(store,seeded,domain='vision',with_note=True):
    s=scenario(domain);pack=prepare_questions(store,s)
    if with_note:
        paper,e,req=seeded
        note=register_literature(store,project_id=s['project_id'],source_kind='paper',source_id=paper['id'],reading_level='metadata_only',
            known_topics=['baseline'],possible_uses=['Possible fixed comparison reference; not yet read'],open_questions=['Need actual source conditions'])
    else:note=None
    packet=nw.prepare_need(store,questions_id=pack['id'],question_id='Q-G1',snapshot=s,query='baseline',required_aspects=['comparison conditions'])
    a=nw.assess_need(store,packet['id'],snapshot=s,assessment=assessment(packet))
    return s,pack,packet,a,note


def read_and_refresh(store,seeded,domain='vision'):
    s,q,p,a,n=prepare(store,seeded,domain)
    reading=nw.propose_reading(store,a['id'],snapshot=s,note_id=n['id'],required_aspects=p['required_aspects'],reason='Only this source is needed for the current aspect')
    e=seeded[1]
    scope=nw.prepare_targeted_bundle(store,reading['id'],snapshot=s,evidence_ids=[e['id']])
    receipt=nw.record_reading(store,scope['id'],snapshot=s,summary='Fixture source discusses baseline comparison under fixed validation.',
        evidence_refs=[{'evidence_id':e['id'],'quote':e['text']}],known_topics=['baseline'],open_questions=['Transfer to current domain is unmeasured'])
    packet=nw.prepare_need(store,questions_id=q['id'],question_id='Q-G1',snapshot=s,query='baseline',required_aspects=p['required_aspects'],reading_receipt_ids=[receipt['id']])
    a=nw.assess_need(store,packet['id'],snapshot=s,assessment=assessment(packet,'supported'))
    return s,q,packet,a,receipt


@pytest.mark.parametrize('domain',['bike','vision','rag','materials'])
def test_end_to_end_current_need_partial_reading_axis_and_next_round(store,seeded,domain):
    s,q,p,a,receipt=read_and_refresh(store,seeded,domain)
    assert a['status']=='sufficient_for_idea_review'
    tp=nw.prepare_transfer(store,a['id'],snapshot=s)
    learning=nw.review_transfer(store,tp['id'],snapshot=s,review=review(tp))
    assert learning['status']=='reviewed_proposal_not_executed'
    assert learning['decision']['target_axis']==s['current_axis'] and not learning['execution_authority']
    result=nw.record_learning_result(store,learning['id'],outcome='reported_no_improvement',
        metrics={'baseline':0.8,'candidate':0.8},conditions={'split':'fixture paired split'},provenance='synthetic://result',note='Fixture only, not actual training')
    next_snapshot=deepcopy(s);next_snapshot['round_id']='next';next_snapshot['experiment_id']='new-fixture-round'
    next_q=prepare_questions(store,next_snapshot)
    p2=nw.prepare_need(store,questions_id=next_q['id'],question_id='Q-G1',snapshot=next_snapshot,query='baseline',required_aspects=['comparison conditions'])
    assert any(c['kind']=='paper_evidence' for c in p2['sources'])
    rc=store.get('round_context',p2['round_context_id'])
    assert any(c['source_id']==learning['id'] for c in rc['hits'])
    assert 'reported_no_improvement' in dump(rc)
    assert not store.all('task') and len(store.all('request'))==1 and not store.all('execution_approval')


def test_metadata_alone_cannot_be_enough_or_support_a_quote(store,seeded):
    s,q,p,a,n=prepare(store,seeded)
    assert p['literature_leads'] and not p['sources'] and a['status']=='needs_targeted_reading'
    o=assessment(p);o['aspects'][0].update(status='supported',citations=[{'source_id':'LN:'+n['id'],'quote':'Possible fixed comparison reference'}])
    with pytest.raises(ValueError):nw.assess_need(store,p['id'],snapshot=s,assessment=o)


def test_assessment_can_cite_the_snapshots_own_observation_verbatim(store):
    s=scenario('vision');pack=prepare_questions(store,s)
    packet=nw.prepare_need(store,questions_id=pack['id'],question_id='Q-G1',snapshot=s,query='baseline',required_aspects=['comparison conditions'])
    obs=s['observations'][0];quote=obs['statement'][:20]
    out={'reason':'Fixture','unresolved_conditions':[],
        'aspects':[{'aspect':'comparison conditions','status':'partial','reason':'Fixture','citations':[{'source_id':obs['id'],'quote':quote}]}]}
    result=nw.assess_need(store,packet['id'],snapshot=s,assessment=out)
    assert result['id']


def test_assessment_can_cite_a_historical_caution_verbatim(store):
    from research_knowledge.round_memory import bind_knowledge,index_project
    s=scenario('vision');pack=prepare_questions(store,s)
    note={'id':'PRS-fixture0001','project_id':s['project_id'],'request_id':'R-fixture0001','question':'Fixture prior search',
        'status':'failed','reason':'Fixture: no supporting evidence found in a prior round','operation_id':'op-fixture0001',
        'report':'fixture://report','artifacts':{},'empirical_effect':'not_measured','execution_authority':False}
    store.put('paper_request_summary',note)
    bind_knowledge(store,s['project_id'],'paper_request_summary',note['id'])
    index_project(store,s['project_id'])
    packet=nw.prepare_need(store,questions_id=pack['id'],question_id='Q-G1',snapshot=s,query='baseline',required_aspects=['comparison conditions'])
    cautions=[c for c in packet['historical_context'] if c['source_id']==note['id']]
    assert cautions
    hc=cautions[0]
    out={'reason':'Fixture','unresolved_conditions':[],
        'aspects':[{'aspect':'comparison conditions','status':'partial','reason':'Fixture','citations':[{'source_id':hc['id'],'quote':hc['text'][:20]}]}]}
    result=nw.assess_need(store,packet['id'],snapshot=s,assessment=out)
    assert result['id']


def test_partial_status_explained_by_a_condition_review_needs_no_citation(store):
    s=scenario('vision');pack=prepare_questions(store,s)
    packet=nw.prepare_need(store,questions_id=pack['id'],question_id='Q-G1',snapshot=s,query='baseline',required_aspects=['comparison conditions'])
    out={'reason':'Fixture','unresolved_conditions':['Current baseline model identity is ambiguous in stored records'],
        'condition_reviews':[{'condition':'Current baseline model identity is ambiguous in stored records','aspect':'comparison conditions',
                               'kind':'state_confirmation','blocking_for_idea_review':False,'reason':'Fixture'}],
        'aspects':[{'aspect':'comparison conditions','status':'partial','reason':'Fixture','citations':[]}]}
    result=nw.assess_need(store,packet['id'],snapshot=s,assessment=out)
    assert result['id']


def test_supported_status_always_needs_a_citation_even_with_a_condition_review(store):
    s=scenario('vision');pack=prepare_questions(store,s)
    packet=nw.prepare_need(store,questions_id=pack['id'],question_id='Q-G1',snapshot=s,query='baseline',required_aspects=['comparison conditions'])
    out={'reason':'Fixture','unresolved_conditions':['Current baseline model identity is ambiguous in stored records'],
        'condition_reviews':[{'condition':'Current baseline model identity is ambiguous in stored records','aspect':'comparison conditions',
                               'kind':'state_confirmation','blocking_for_idea_review':False,'reason':'Fixture'}],
        'aspects':[{'aspect':'comparison conditions','status':'supported','reason':'Fixture','citations':[]}]}
    with pytest.raises(ValueError,match='Source citations required'):nw.assess_need(store,packet['id'],snapshot=s,assessment=out)


def test_citing_text_not_actually_in_the_cited_observation_is_still_rejected(store):
    s=scenario('vision');pack=prepare_questions(store,s)
    packet=nw.prepare_need(store,questions_id=pack['id'],question_id='Q-G1',snapshot=s,query='baseline',required_aspects=['comparison conditions'])
    obs=s['observations'][0]
    out={'reason':'Fixture','unresolved_conditions':[],
        'aspects':[{'aspect':'comparison conditions','status':'partial','reason':'Fixture',
                    'citations':[{'source_id':obs['id'],'quote':'completely fabricated text not present anywhere'}]}]}
    with pytest.raises(ValueError,match='exact contiguous'):nw.assess_need(store,packet['id'],snapshot=s,assessment=out)


def test_no_relevant_knowledge_is_valid_and_does_not_trigger_external_search(store,seeded):
    s,q,p,a,n=prepare(store,seeded,with_note=False)
    assert a['status']=='no_relevant_registered_knowledge'
    tp=nw.prepare_transfer(store,a['id'],snapshot=s)
    r=nw.review_transfer(store,tp['id'],snapshot=s,review=review(tp,'no_transfer'))
    assert r['status']=='no_transfer' and len(store.all('request'))==1 and not store.all('targeted_reading')


@pytest.mark.parametrize('status',['partial','conflicting'])
def test_partial_and_conflicting_aspects_require_reading_and_cannot_be_proposed(store,seeded,status):
    s,q,p,a,receipt=read_and_refresh(store,seeded)
    a=nw.assess_need(store,p['id'],snapshot=s,assessment=assessment(p,status))
    assert a['status']=='needs_targeted_reading'
    tp=nw.prepare_transfer(store,a['id'],snapshot=s)
    with pytest.raises(ValueError,match='Unresolved'):nw.review_transfer(store,tp['id'],snapshot=s,review=review(tp))
    held=nw.review_transfer(store,tp['id'],snapshot=s,review=review(tp,'hold'))
    assert held['status']=='hold'


def test_sources_available_is_not_an_automatic_sufficiency_judgment(store,seeded):
    s,q,p,a,receipt=read_and_refresh(store,seeded)
    assert p['status']=='awaiting_sufficiency_assessment'
    o=assessment(p,'supported');o['unresolved_conditions']=['Unknown dataset comparability']
    r=nw.assess_need(store,p['id'],snapshot=s,assessment=o)
    assert r['status']=='needs_condition_classification'


def test_only_selected_source_and_unresolved_aspect_can_be_read(store,seeded):
    s,q,p,a,n=prepare(store,seeded)
    for note,aspects in [('not-a-hit',p['required_aspects']),(n['id'],['unrelated aspect'])]:
        with pytest.raises(ValueError):nw.propose_reading(store,a['id'],snapshot=s,note_id=note,required_aspects=aspects,reason='fixture')
    assert not store.all('targeted_reading')


def test_candidate_full_text_is_not_downloaded_or_assumed_read(store,seeded):
    s,q,p,a,n=prepare(store,seeded,with_note=False)
    c=store.put('candidate',{'id':'C-fixture','title':'Baseline methods','doi':'fixture','landing_url':'https://example.invalid','authors':[]})
    n=register_literature(store,project_id=s['project_id'],source_kind='candidate',source_id=c['id'],reading_level='metadata_only',known_topics=['baseline'],possible_uses=[],open_questions=['Unread'])
    p=nw.prepare_need(store,questions_id=q['id'],question_id='Q-G1',snapshot=s,query='baseline',required_aspects=['comparison conditions'])
    a=nw.assess_need(store,p['id'],snapshot=s,assessment=assessment(p))
    r=nw.propose_reading(store,a['id'],snapshot=s,note_id=n['id'],required_aspects=p['required_aspects'],reason='Need source')
    assert r['action']=='obtain_full_text_after_user_permission'
    with pytest.raises(ValueError,match='separately obtained'):nw.prepare_targeted_bundle(store,r['id'],snapshot=s,evidence_ids=[seeded[1]['id']])
    assert not store.all('reading_receipt') and len(store.all('request'))==1


@pytest.mark.parametrize('question_id,status',[('Q-G2','local_comparison_required'),('Q-G3','needs_context')])
def test_non_knowledge_questions_do_not_retrieve_or_spawn_paper_reading(store,question_id,status):
    s=scenario('bike');q=prepare_questions(store,s)
    p=nw.prepare_need(store,questions_id=q['id'],question_id=question_id,snapshot=s,query='baseline',required_aspects=['fixture'])
    assert p['status']==status and not p['round_context_id']
    with pytest.raises(ValueError):nw.assess_need(store,p['id'],snapshot=s,assessment=assessment(p))
    assert not store.all('round_context')


def test_wrong_experiment_and_changed_source_invalidate_packets_and_reading(store,seeded):
    s,q,p,a,receipt=read_and_refresh(store,seeded)
    changed=deepcopy(s);changed['current_axis']='different axis'
    with pytest.raises(ValueError):nw.check_need(store,p['id'],changed)
    e=seeded[1];e['text']='The source text was corrected and no longer supports the prior quotation.';store.put('evidence',e)
    with pytest.raises(ValueError):nw.check_reading(store,receipt['id'],s)
    with pytest.raises(ValueError):nw.check_need(store,p['id'],s)


def test_stale_historical_interpretation_is_hidden_and_next_context_invalidated(store,seeded):
    s,q,p,a,receipt=read_and_refresh(store,seeded);tp=nw.prepare_transfer(store,a['id'],snapshot=s)
    r=nw.review_transfer(store,tp['id'],snapshot=s,review=review(tp))
    rc=prepare_round_context(store,project_id=s['project_id'],round_id='next',question='baseline',constraints=[])
    e=seeded[1];e['text']='Correction removed the quotation.';store.put('evidence',e)
    assert not nw.learning_view(store,r)['source_current']
    assert not validate_round_context(store,rc['id'])['sources_current']
    cards=search_memory(store,s['project_id'],'baseline')
    assert all(c['role']!='plan_decision' for c in cards)


def test_results_change_retrieval_revision_and_cannot_claim_execution_for_rejected_idea(store,seeded):
    s,q,p,a,receipt=read_and_refresh(store,seeded);tp=nw.prepare_transfer(store,a['id'],snapshot=s)
    r=nw.review_transfer(store,tp['id'],snapshot=s,review=review(tp,'reject'))
    rc=prepare_round_context(store,project_id=s['project_id'],round_id='next',question='baseline',constraints=[])
    with pytest.raises(ValueError):nw.record_learning_result(store,r['id'],outcome='reported_improvement',metrics={'score':1},conditions={'split':'x'},provenance='fixture',note='fixture')
    nw.record_learning_result(store,r['id'],outcome='not_run',metrics={},conditions={},provenance='fixture',note='Rejected; kept baseline')
    assert not validate_round_context(store,rc['id'])['sources_current']


@pytest.mark.parametrize('action',['retain','refine','switch','audit'])
def test_axis_is_a_proposal_only_even_when_switching(store,seeded,action):
    s,q,p,a,receipt=read_and_refresh(store,seeded);before=deepcopy(s)
    tp=nw.prepare_transfer(store,a['id'],snapshot=s);o=review(tp,action=action)
    if action!='retain':o['target_axis']='candidate alternative axis'
    r=nw.review_transfer(store,tp['id'],snapshot=s,review=o)
    assert not r['axis_change_authorized'] and not r['planning_eligible'] and s==before


class Fake:
    model='test-model';last_usage={};last_metadata={}
    def __init__(self,invalid=False):self.calls=0;self.invalid=invalid
    def json_call(self,**kw):
        self.calls+=1;self.last_instructions=kw['instructions'];p=json.loads(kw['content'][0]['text'])
        o=assessment(p,'supported') if kw['name']=='need_sufficiency_review' else review(p)
        if self.invalid:o['aspects'][0]['citations'][0]['quote']='Not a real source quotation anywhere'
        return o,{'input_tokens':100,'output_tokens':50,'total_tokens':150}


def test_consultation_needs_explicit_scope_and_tracks_usage_without_retry(store,seeded):
    s,q,p,a,receipt=read_and_refresh(store,seeded)
    req=nw.request_consultation(store,'need_packet',p['id'],snapshot=s,model='test-model')
    fake=Fake()
    with pytest.raises(PermissionError):nw.run_consultation(store,p['id'],snapshot=s,request_id=req['id'],provider=fake)
    assert fake.calls==0
    decide(store,req['id'],approve=True,note='Fixture approval for mocked call only')
    r=nw.run_consultation(store,p['id'],snapshot=s,request_id=req['id'],provider=fake)
    assert r['origin']=='model_sufficiency_assessment_not_human_approval'
    assert store.get('request',req['id'])['usage']['calls']==1
    assert store.all('usage')[-1]['usage']['total_tokens']==150
    with pytest.raises(ValueError,match='already attempted'):nw.run_consultation(store,p['id'],snapshot=s,request_id=req['id'],provider=fake)
    assert fake.calls==1
    tp=nw.prepare_transfer(store,r['id'],snapshot=s)
    req2=nw.request_consultation(store,'transfer_packet',tp['id'],snapshot=s,model='test-model')
    decide(store,req2['id'],approve=True,note='Fixture mocked transfer approval')
    r2=nw.run_consultation(store,tp['id'],snapshot=s,request_id=req2['id'],provider=fake)
    assert r2['origin']=='model_transfer_review_not_human_approval' and fake.calls==2


def test_invalid_provider_output_remains_quarantined_and_paid_attempt_counted(store,seeded):
    s,q,p,a,receipt=read_and_refresh(store,seeded)
    req=nw.request_consultation(store,'need_packet',p['id'],snapshot=s,model='test-model')
    decide(store,req['id'],approve=True,note='Fixture mocked approval')
    count=len(store.all('need_assessment'));fake=Fake(invalid=True)
    r=nw.run_consultation(store,p['id'],snapshot=s,request_id=req['id'],provider=fake)
    assert r['status']=='failed' and len(store.all('need_assessment'))==count
    assert store.all('provider_output') and store.get('request',req['id'])['usage']['calls']==1


def test_a_fresh_request_id_can_retry_after_a_failed_attempt_with_feedback(store,seeded):
    """'Consultation already attempted' only guards the SAME request_id from a second paid
    call; a caller-level retry (fresh request_id, same packet) must remain possible so a
    structurally-invalid output (not a genuine judgement) can be self-corrected."""
    s,q,p,a,receipt=read_and_refresh(store,seeded)
    req=nw.request_consultation(store,'need_packet',p['id'],snapshot=s,model='test-model')
    decide(store,req['id'],approve=True,note='Fixture mocked approval')
    fake=Fake(invalid=True)
    first=nw.run_consultation(store,p['id'],snapshot=s,request_id=req['id'],provider=fake)
    assert first['status']=='failed'
    req2=nw.request_consultation(store,'need_packet',p['id'],snapshot=s,model='test-model')
    decide(store,req2['id'],approve=True,note='Fixture mocked retry approval')
    fake.invalid=False
    second=nw.run_consultation(store,p['id'],snapshot=s,request_id=req2['id'],provider=fake,retry_note='Attempt 1 was rejected (exact_source_quote_required).')
    assert second['status']!='failed'
    assert fake.calls==2
    assert 'exact_source_quote_required' in fake.last_instructions


def test_origin_cannot_spoof_human_or_model_validation(store,seeded):
    s,q,p,a,receipt=read_and_refresh(store,seeded)
    with pytest.raises(ValueError):nw.assess_need(store,p['id'],snapshot=s,assessment=assessment(p,'supported'),origin='human_approved')
    with pytest.raises(ValueError):nw.assess_need(store,p['id'],snapshot=s,assessment=assessment(p,'supported'),origin='model_sufficiency_assessment_not_human_approval',task_id='missing-task')


def test_negative_decisions_and_user_notes_are_exported_without_overwrite(store,seeded,tmp_path):
    from research_knowledge.wiki import export_wiki
    s,q,p,a,n=prepare(store,seeded,with_note=False);tp=nw.prepare_transfer(store,a['id'],snapshot=s)
    r=nw.review_transfer(store,tp['id'],snapshot=s,review=review(tp,'no_transfer'))
    vault=tmp_path/'vault';(vault/'user_notes').mkdir(parents=True)
    (vault/'user_notes'/'mine.md').write_text('private user note',encoding='utf-8')
    export_wiki(store,vault)
    assert (vault/'learning'/(r['id']+'.md')).is_file()
    assert (vault/'needs'/(p['id']+'.md')).is_file()
    assert (vault/'user_notes'/'mine.md').read_text(encoding='utf-8')=='private user note'
    assert search_memory(store,'unrelated-project','baseline')==[]


def test_repeat_requires_explicit_justification_after_reported_failure(store,seeded):
    s,q,p,a,receipt=read_and_refresh(store,seeded);tp=nw.prepare_transfer(store,a['id'],snapshot=s)
    r=nw.review_transfer(store,tp['id'],snapshot=s,review=review(tp))
    nw.record_learning_result(store,r['id'],outcome='reported_no_improvement',metrics={'before':1,'after':1},conditions={'fixed':'fixture'},provenance='fixture',note='No improvement in fixture')
    next_s=deepcopy(s);next_s['round_id']='next';next_s['experiment_id']='next'
    q2=prepare_questions(store,next_s)
    p2=nw.prepare_need(store,questions_id=q2['id'],question_id='Q-G1',snapshot=next_s,query='baseline',required_aspects=['comparison conditions'])
    a2=nw.assess_need(store,p2['id'],snapshot=next_s,assessment=assessment(p2,'supported'))
    tp2=nw.prepare_transfer(store,a2['id'],snapshot=next_s);o=review(tp2)
    with pytest.raises(ValueError,match='repeating'):nw.review_transfer(store,tp2['id'],snapshot=next_s,review=o)
    o['repeat_rationale']='Fixture changes the previously untested condition; not a claim of measured benefit'
    assert nw.review_transfer(store,tp2['id'],snapshot=next_s,review=o)['status']=='reviewed_proposal_not_executed'


def test_cli_need_retrieval_and_missing_assessment(tmp_path,store,capsys):
    from research_knowledge.cli import main
    s=scenario();q=prepare_questions(store,s);path=tmp_path/'snapshot.json';path.write_text(dump(s),encoding='utf-8')
    assert main(['--data',str(store.root),'need-prepare',q['id'],'Q-G1','--snapshot',str(path),'--query','baseline','--aspects','conditions'])==0
    p=json.loads(capsys.readouterr().out);a=tmp_path/'assessment.json';a.write_text(dump(assessment(p)),encoding='utf-8')
    assert main(['--data',str(store.root),'need-assess',p['id'],'--snapshot',str(path),'--assessment',str(a)])==0
    assert json.loads(capsys.readouterr().out)['status']=='no_relevant_registered_knowledge'


def test_missing_knowledge_can_request_user_permission_without_searching(store,seeded):
    s,q,p,a,n=prepare(store,seeded,with_note=False)
    f=nw.request_missing_knowledge(store,a['id'],snapshot=s,model='test-model')
    req=store.get('request',f['request_id'])
    assert req['origin']=='agent' and req['status']=='pending' and req['usage']['calls']==0
    assert nw.request_missing_knowledge(store,a['id'],snapshot=s,model='test-model')['id']==f['id']
    assert not store.all('discovery') and not store.all('task')


def test_quote_existence_is_not_a_semantic_proof(store,seeded):
    s,q,p,a,receipt=read_and_refresh(store,seeded)
    o=assessment(p,'supported')
    o['aspects'][0]['reason']='Deliberately false fixture interpretation: a baseline quote proves all domains improve'
    r=nw.assess_need(store,p['id'],snapshot=s,assessment=o)
    assert r['verification']=='exact_quote_presence_checked_semantic_judgment_not_proven'
    # This fixture documents the limit. A source-position validator cannot establish entailment.
    assert not r['execution_authority']


def test_cannot_retain_axis_while_changing_it_or_skip_alternatives(store,seeded):
    s,q,p,a,receipt=read_and_refresh(store,seeded);tp=nw.prepare_transfer(store,a['id'],snapshot=s)
    o=review(tp);o['target_axis']='different'
    with pytest.raises(ValueError,match='Retain'):nw.review_transfer(store,tp['id'],snapshot=s,review=o)
    o=review(tp);o['alternatives']['no_change']=''
    with pytest.raises(ValueError):nw.review_transfer(store,tp['id'],snapshot=s,review=o)


def test_six_registered_papers_do_not_become_six_readings(store,seeded):
    s,q,p,a,n=prepare(store,seeded)
    for i in range(5):
        c=store.put('candidate',{'id':'C-'+str(i),'title':'Unrelated temperature source '+str(i),'doi':'fixture','landing_url':'https://example.invalid','authors':[]})
        register_literature(store,project_id=s['project_id'],source_kind='candidate',source_id=c['id'],reading_level='metadata_only',known_topics=['temperature'],possible_uses=[],open_questions=['Unread'])
    p=nw.prepare_need(store,questions_id=q['id'],question_id='Q-G1',snapshot=s,query='baseline',required_aspects=['comparison conditions'])
    a=nw.assess_need(store,p['id'],snapshot=s,assessment=assessment(p))
    r=nw.propose_reading(store,a['id'],snapshot=s,note_id=n['id'],required_aspects=p['required_aspects'],reason='Current question only')
    assert len(store.all('literature_note'))==6 and len(store.all('targeted_reading'))==1
    assert len(p['literature_leads'])==1 and not store.all('reading_receipt')


@pytest.mark.parametrize('mutation',['missing_aspect','duplicate_aspect','fake_quote','unknown_aspect'])
def test_sufficiency_coverage_requires_complete_current_question_and_real_quotes(store,seeded,mutation):
    s,q,p,a,receipt=read_and_refresh(store,seeded);o=assessment(p,'supported')
    if mutation=='missing_aspect':o['aspects']=[]
    if mutation=='duplicate_aspect':o['aspects'].append(deepcopy(o['aspects'][0]))
    if mutation=='fake_quote':o['aspects'][0]['citations'][0]['quote']='A fabricated proof of improvement in every task'
    if mutation=='unknown_aspect':o['aspects'][0]['aspect']='unrelated question'
    with pytest.raises(ValueError):nw.assess_need(store,p['id'],snapshot=s,assessment=o)


def test_consultation_cannot_spend_another_packets_approval(store,seeded):
    s,q,p,a,receipt=read_and_refresh(store,seeded)
    req=nw.request_consultation(store,'need_packet',p['id'],snapshot=s,model='test-model')
    decide(store,req['id'],approve=True,note='Fixture approval')
    tp=nw.prepare_transfer(store,a['id'],snapshot=s);fake=Fake()
    with pytest.raises(ValueError,match='differs'):nw.run_consultation(store,tp['id'],snapshot=s,request_id=req['id'],provider=fake)
    assert fake.calls==0 and store.get('request',req['id'])['usage']['calls']==0


def test_project_isolation_for_reading_receipts(store,seeded):
    s,q,p,a,receipt=read_and_refresh(store,seeded)
    other=deepcopy(s);other['project_id']='other-project';q2=prepare_questions(store,other)
    with pytest.raises(ValueError):nw.prepare_need(store,questions_id=q2['id'],question_id='Q-G1',snapshot=other,query='baseline',required_aspects=['conditions'],reading_receipt_ids=[receipt['id']])


def test_existing_approved_insight_path_can_complete_reading_and_link_transfer(store,seeded):
    from research_knowledge.insights import request_insight,extract_insights,review_insights
    from test_insights import Fake as InsightFake
    s,q,p,a,n=prepare(store,seeded)
    reading=nw.propose_reading(store,a['id'],snapshot=s,note_id=n['id'],required_aspects=p['required_aspects'],reason='Fixture need')
    e=seeded[1]
    link=nw.prepare_targeted_bundle(store,reading['id'],snapshot=s,evidence_ids=[e['id']])
    req=request_insight(store,link['bundle_id'],origin='user',model='test-model',intent='Fixture scope for mocked extraction and review')
    fake=InsightFake();draft=extract_insights(store,link['bundle_id'],request_id=req['id'],provider=fake)
    reviewed=review_insights(store,draft['id'],request_id=req['id'],provider=fake)
    receipt=nw.record_reading(store,link['id'],snapshot=s,summary='Fixture inspection of baseline comparison scope.',
        evidence_refs=[{'evidence_id':e['id'],'quote':e['text']}],known_topics=['baseline'],open_questions=['Current domain effects unmeasured'])
    p2=nw.prepare_need(store,questions_id=q['id'],question_id='Q-G1',snapshot=s,query='baseline',required_aspects=p['required_aspects'],reading_receipt_ids=[receipt['id']])
    a2=nw.assess_need(store,p2['id'],snapshot=s,assessment=assessment(p2,'supported'))
    tp=nw.prepare_transfer(store,a2['id'],snapshot=s,insight_id=reviewed['id'])
    assert tp['insight']['id']==reviewed['id'] and len(fake.calls)==2
    assert nw.review_transfer(store,tp['id'],snapshot=s,review=review(tp))['status']=='reviewed_proposal_not_executed'


def test_reject_insight_from_different_question_even_in_same_project(store,seeded):
    from research_knowledge.insights import prepare_insight,request_insight,extract_insights,review_insights
    from test_insights import Fake as InsightFake
    s,q,p,a,receipt=read_and_refresh(store,seeded)
    context={'project_id':s['project_id'],'round_id':s['round_id'],'experiment_id':s['experiment_id'],
        'objective':s['objective'],'question':'An unrelated experiment question','problem':'different need','constraints':s['constraints']}
    b=prepare_insight(store,paper_id=seeded[0]['id'],context=context,evidence_ids=[seeded[1]['id']])
    req=request_insight(store,b['id'],origin='user',model='test-model',intent='Fixture mocked scope')
    fake=InsightFake();d=extract_insights(store,b['id'],request_id=req['id'],provider=fake);r=review_insights(store,d['id'],request_id=req['id'],provider=fake)
    p2=nw.prepare_need(store,questions_id=q['id'],question_id='Q-G1',snapshot=s,query='baseline',required_aspects=p['required_aspects'],reading_receipt_ids=[receipt['id']])
    a2=nw.assess_need(store,p2['id'],snapshot=s,assessment=assessment(p2,'supported'))
    with pytest.raises(ValueError,match='another experiment question'):nw.prepare_transfer(store,a2['id'],snapshot=s,insight_id=r['id'])


def test_full_snapshot_not_just_question_is_available_for_model_assessment(store,seeded):
    s,q,p,a,n=prepare(store,seeded)
    assert p['snapshot']==s and p['snapshot'] is not s


def test_recalled_hold_is_in_sufficiency_packet_as_history_not_paper_fact(store,seeded):
    s,q,p,a,receipt=read_and_refresh(store,seeded);tp=nw.prepare_transfer(store,a['id'],snapshot=s)
    o=review(tp,'hold');o['rationale']='Previous fixture hold: unresolved annotation agreement'
    r=nw.review_transfer(store,tp['id'],snapshot=s,review=o)
    next_s=deepcopy(s);next_s.update(round_id='next',experiment_id='next')
    q2=prepare_questions(store,next_s)
    p2=nw.prepare_need(store,questions_id=q2['id'],question_id='Q-G1',snapshot=next_s,query='baseline',required_aspects=['comparison conditions'])
    history=[c for c in p2['historical_context'] if c['source_id']==r['id']]
    assert history and history[0]['role']=='caution' and 'annotation agreement' in history[0]['text']
    assert all(s['kind']!='caution' for s in p2['sources'])


def test_unmeasured_effect_does_not_prevent_proposing_controlled_test(store,seeded):
    s,q,p,a,receipt=read_and_refresh(store,seeded);tp=nw.prepare_transfer(store,a['id'],snapshot=s)
    o=review(tp);o['empirical_questions']=['Will this improve the fixed held-out metric? Not measured yet.']
    r=nw.review_transfer(store,tp['id'],snapshot=s,review=o)
    assert r['status']=='reviewed_proposal_not_executed' and r['empirical_effect']=='not_measured'


@pytest.mark.parametrize('kind,blocks,expected',[
    ('paper_evidence',True,'needs_targeted_reading'),
    ('state_confirmation',True,'needs_context'),
    ('empirical_test',True,'needs_local_comparison'),
    ('empirical_test',False,'sufficient_for_idea_review'),
    ('execution_permission',False,'sufficient_for_idea_review'),
])
def test_unresolved_conditions_route_by_kind_not_automatically_to_reading(store,seeded,kind,blocks,expected):
    s,q,p,a,receipt=read_and_refresh(store,seeded)
    o=assessment(p,'supported');o['unresolved_conditions']=['One unresolved current question']
    o['condition_reviews']=[{'condition':o['unresolved_conditions'][0],'aspect':p['required_aspects'][0],
        'kind':kind,'blocking_for_idea_review':blocks,'reason':'Typed current need, not general paper coverage'}]
    result=nw.assess_need(store,p['id'],snapshot=s,assessment=o)
    assert result['status']==expected
    if expected!='needs_targeted_reading':
        with pytest.raises(ValueError):nw.propose_reading(store,result['id'],snapshot=s,note_id='not-selected',required_aspects=p['required_aspects'],reason='Must not force paper reading')


def test_conflicting_experiment_records_require_state_confirmation():
    packet={'sources':[{'id':'A','kind':'experimental_observation'},{'id':'B','kind':'experimental_observation'}],'literature_leads':[]}
    output={'aspects':[{'status':'conflicting','citations':[{'source_id':'A'},{'source_id':'B'}]}],'unresolved_conditions':['Log mismatch']}
    assert nw._assessment_status(output,packet)=='needs_context'


def test_conflicting_aspect_citing_both_a_paper_and_a_live_observation_still_needs_state_confirmation():
    """A conflict is not only 'experimental' when every citation on it is an observation: a paper
    claim that disagrees with one live observation is exactly the state-vs-paper conflict more
    reading cannot resolve, so one experimental_observation citation must be enough to route here."""
    packet={'sources':[{'id':'A','kind':'experimental_observation'},{'id':'B','kind':'paper_evidence'}],'literature_leads':[]}
    output={'aspects':[{'aspect':'x','status':'conflicting','citations':[{'source_id':'A'},{'source_id':'B'}]}],'unresolved_conditions':[]}
    assert nw._assessment_status(output,packet)=='needs_context'


def test_typed_conditions_cannot_omit_an_unresolved_requirement(store,seeded):
    s,q,p,a,receipt=read_and_refresh(store,seeded);o=assessment(p,'supported')
    o['unresolved_conditions']=['Known missing current condition'];o['condition_reviews']=[]
    with pytest.raises(ValueError,match='Classify every'):nw.assess_need(store,p['id'],snapshot=s,assessment=o)


@pytest.mark.parametrize('scope,expected',[('paper_content','needs_targeted_reading'),('experiment_applicability','needs_targeted_reading'),('empirical_effect','needs_local_comparison'),('current_state','needs_context')])
def test_declared_aspect_scope_determines_where_missing_evidence_is_resolved(store,seeded,scope,expected):
    s,q,p,a,receipt=read_and_refresh(store,seeded)
    p2=nw.prepare_need(store,questions_id=q['id'],question_id='Q-G1',snapshot=s,query='baseline',required_aspects=['comparison conditions'],
        reading_receipt_ids=[receipt['id']],aspect_scopes={'comparison conditions':scope})
    o=assessment(p2);o['aspects'][0]['assessment_scope']=scope
    r=nw.assess_need(store,p2['id'],snapshot=s,assessment=o)
    assert r['status']==expected


def test_model_cannot_silently_turn_paper_content_into_empirical_effect(store,seeded):
    s,q,p,a,receipt=read_and_refresh(store,seeded)
    p2=nw.prepare_need(store,questions_id=q['id'],question_id='Q-G1',snapshot=s,query='baseline',required_aspects=['comparison conditions'],
        reading_receipt_ids=[receipt['id']],aspect_scopes={'comparison conditions':'paper_content'})
    o=assessment(p2,'supported');o['aspects'][0]['assessment_scope']='empirical_effect'
    with pytest.raises(ValueError,match='declared'):nw.assess_need(store,p2['id'],snapshot=s,assessment=o)
    o['aspects'][0]['assessment_scope']='paper_content';o['unresolved_conditions']=['Effect not measured yet']
    o['condition_reviews']=[{'condition':'Effect not measured yet','aspect':'comparison conditions','kind':'empirical_test','blocking_for_idea_review':False,'reason':'Effect is a later paired test question'}]
    assert nw.assess_need(store,p2['id'],snapshot=s,assessment=o)['status']=='sufficient_for_idea_review'


def test_scope_map_must_cover_exact_current_question_aspects(store):
    s=scenario();q=prepare_questions(store,s)
    with pytest.raises(ValueError,match='scope'):nw.prepare_need(store,questions_id=q['id'],question_id='Q-G1',snapshot=s,query='baseline',required_aspects=['one'],aspect_scopes={'different':'paper_content'})
    assert not store.all('need_packet')
