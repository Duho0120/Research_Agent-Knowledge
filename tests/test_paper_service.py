from pathlib import Path
from copy import deepcopy
import json,sqlite3,shutil
import pytest
from research_knowledge import paper_service as ps
from research_knowledge.service_runtime import ServiceRuntime
from research_knowledge.store import Store
from research_knowledge.paper_budget import PaperBudget,PolicyProvider,configure
from research_knowledge.round_memory import search_memory
from test_reading_context import ReadingModel,seed
from test_insights import Fake as InsightModel


def spec(name='retrieval'):
    return {'project_name':name,'question':name+' source method assumptions comparison','objective':'Assess one evidence-backed change',
        'problem':'Synthetic unresolved mechanism','metric':'supplied_metric','metric_direction':'min','success_criterion':'supplied metric','constraints':['No training or original integration'],
        'execution_conditions':{'evaluation':'fixed-v1','context':name},
        'observations':[{'id':'O-fixture','statement':name+' synthetic evidence gap','provenance':'fixture://observation','verification':'synthetic'}],
        'axis':{'experiment_revision':'v1','baseline_revision':'b1','current_axis':{'id':'representation','label':'Representation','rationale':'Synthetic question'},
          'elements':[{'id':'candidate','description':'One logical configuration','value':'baseline'},{'id':'controls','description':'Fixed supplied conditions','value':{'evaluation':'fixed-v1'}}],
          'allowed_targets':['candidate'],'fixed_elements':['controls']},'paper_ids':['P-context-fixture']}


class Model(ReadingModel):
    def __init__(self,decision='applicable',bad_stage=None):super().__init__(decision);self.bad_stage=bad_stage
    def json_call(self,**kw):
        if kw['name']==self.bad_stage:
            self.calls.append(kw);return {'invalid':True},{'input_tokens':100,'output_tokens':100,'total_tokens':200}
        name=kw['name'];p=json.loads(kw['content'][0]['text'])
        if name in {'research_query_generation','research_candidate_screening'}:
            from test_search_workflow import Model as SearchModel
            self.calls.append(kw);out,usage=SearchModel().json_call(**kw)
            if name=='research_candidate_screening':
                for row in out['decisions']:
                    if row['relevance']=='direct':row['reading_value']['context_refs']=['B-current']
            self.last_usage=usage;return out,usage
        if name.startswith('experiment_insight_'):
            self.calls.append(kw);out,usage=InsightModel().json_call(**kw);usage['input_tokens_details']={'cached_tokens':0};self.last_usage=usage;return out,usage
        if name=='workflow_single_change':
            self.calls.append(kw);out={'idea_key':p['choices'][0]['idea_key'],'target_element':p['axis']['spec']['allowed_targets'][0],
               'proposed_value_json':'"reviewed-candidate"','reason':'Synthetic one-element proposal'}
        elif name=='need_sufficiency_review':
            self.calls.append(kw);e=next(e for e in p['sources'] if e['kind']=='paper_evidence')
            out={'reason':'Synthetic sufficient registered evidence','unresolved_conditions':[],'condition_reviews':[],
                 'aspects':[{'aspect':a,'assessment_scope':p['aspect_scopes'][a],'status':'supported','reason':'Synthetic reference only',
                  'citations':[{'source_id':e['id'],'quote':e['text']}]} for a in p['required_aspects']]}
        elif name=='paper_source_identity':
            self.calls.append(kw);e=p['front_matter'][0]
            out={'material_type':'preprint','title':'Synthetic fixture study','authors':['Fixture Author'],'venue':'Synthetic public repository',
                'identity_locator':'https://example.invalid/synthetic-source','reason':'Fixture identity only, not a real publication',
                'peer_review_status':'not_peer_reviewed','citations':[{'evidence_id':e['id'],'quote':e['text']}]}
            from conftest import fixture_wire_citations
            out=fixture_wire_citations(out,p)
        elif name=='experiment_plan_generation':
            out,usage=super().json_call(**kw);out['experiment_plan']['metric_direction']=p['experiment_context']['experiment_spec']['metric_direction']
            return out,usage
        else:return super().json_call(**kw)
        self.last_usage={'input_tokens':100,'output_tokens':100,'total_tokens':200,'input_tokens_details':{'cached_tokens':0}};return out,self.last_usage


def setup(tmp_path,name='retrieval',decision='applicable',bad_stage=None):
    service=Store(tmp_path/'service');r=ps.start(service,spec(name),intent='Synthetic workflow request only',request_key='request-'+name)
    fixture,*_=seed(tmp_path/'fixture',domain=name);project=ps.project_store(service,r)
    with fixture.connect() as src,project.connect() as dst:src.backup(dst)
    for p in fixture.root.iterdir():
        if p.is_dir():shutil.copytree(p,project.root/p.name)
    model=Model(decision,bad_stage);ledger=Store(tmp_path/'ledger')
    runtime=ServiceRuntime(service,lambda operation:PolicyProvider(model,PaperBudget(operation,ledger=ledger),max_input_bytes=200000))
    return service,r,project,model,ledger,runtime


@pytest.mark.parametrize('domain',['retrieval','image processing','materials'])
def test_single_request_to_user_review_publish_wiki_and_next_round(tmp_path,domain):
    service,r,project,model,ledger,runtime=setup(tmp_path,name=domain)
    blocked=ps.advance(service,r['id'],runtime)
    assert blocked['status']=='awaiting_external_approval' and not model.calls
    ps.grant_external(service,r['id'],note='Simulated trusted-user external scope approval, no real API')
    waiting=ps.advance(service,r['id'],runtime)
    assert waiting['status']=='awaiting_review',waiting['reason']
    assert len(model.calls)==8 and not project.all('wiki_head')
    assert waiting['data']['review_card']['declared_change']['target_element']=='candidate'
    assert waiting['data']['review_card']['source_evidence']
    assert waiting['data']['change_spec']['target_element']=='candidate'
    assert not project.all('audit_result') and not project.all('execution_approval')
    ps.review(service,r['id'],decision='approve',note='Synthetic user approves knowledge and discussion only',runtime=runtime)
    done=ps.advance(service,r['id'],runtime)
    assert done['status']=='completed',done['reason']
    assert project.all('wiki_head') and Path(done['data']['vault']).is_dir()
    before=len(model.calls)
    assert ps.advance(service,r['id'],runtime)['status']=='completed' and len(model.calls)==before
    rendered=ps.report(service,r['id']);assert Path(rendered['report']).is_file()
    cards=search_memory(project,r['project_id'],domain+' source method',limit=50)
    assert any(c['source_kind']=='wiki_head' for c in cards)
    assert any(c['source_kind']=='paper_request_summary' and c['role']=='caution' for c in cards)
    assert len({c['operation_id'] for c in ledger.all('paper_spend')})==1
    # New round in the same topic uses the same project folder and reads prior
    # sources, rather than manually copying a database or forcing new research.
    second=spec(domain);second.pop('paper_ids')
    r2=ps.start(service,second,intent='Synthetic second round')
    assert r2['project_id']==r['project_id']
    ps.grant_external(service,r2['id'],note='Synthetic scope approval')
    reused=ps.advance(service,r2['id'],runtime)
    assert reused['status']=='completed_reused',reused['reason']


@pytest.mark.parametrize('decision,expected',[('no_transfer','no_transfer'),('needs_more_evidence','insufficient_evidence'),('conflicting','no_transfer')])
def test_non_success_outcomes_record_and_stop_without_forced_ideas(tmp_path,decision,expected):
    service,r,project,model,ledger,runtime=setup(tmp_path,decision=decision)
    ps.grant_external(service,r['id'],note='Synthetic scope')
    done=ps.advance(service,r['id'],runtime)
    assert done['status']==expected,done['reason']
    assert len(model.calls)==2 and not project.all('experiment_plan') and not project.all('wiki_head')
    ps.report(service,r['id'])
    assert project.all('paper_request_summary')[0]['status']==expected


@pytest.mark.parametrize('decision,expected',[('hold','held'),('reject','rejected')])
def test_user_can_hold_or_reject_without_publishing(tmp_path,decision,expected):
    service,r,project,model,ledger,runtime=setup(tmp_path);ps.grant_external(service,r['id'],note='Synthetic')
    assert ps.advance(service,r['id'],runtime)['status']=='awaiting_review'
    result=ps.review(service,r['id'],decision=decision,note='Synthetic user decision',runtime=runtime)
    assert result['status']==expected and not project.all('wiki_head')
    assert ps.advance(service,r['id'],runtime)['status']==expected


class _FakeStore:
    def __init__(self,packet,**extra_records):
        self.records={'need_packet':{packet['id']:packet}}
        for kind,records in extra_records.items():self.records[kind]=records
    def get(self,kind,key):
        try:return self.records[kind][key]
        except KeyError:raise ValueError('Unexpected lookup')


def test_step_assess_retries_then_gives_up_after_max_attempts(monkeypatch):
    """A structurally-invalid assess output (bad JSON, bad citation) is the model's own
    mistake, not a genuine 'insufficient evidence' judgement - it must get bounded, visible
    retries (feeding back the rejection) before the request is left for human inspection."""
    from research_knowledge import service_runtime as sr
    seen_retry_notes=[]
    def fake_request_consultation(s,kind,packet_id,*,snapshot,model,origin,intent):
        return {'id':'R-fake'+str(len(seen_retry_notes))}
    def fake_run_consultation(s,packet_id,*,snapshot,request_id,provider,retry_note=None):
        seen_retry_notes.append(retry_note)
        return {'status':'failed','failure_diagnostic':{'reason_code':'exact_source_quote_required'}}
    monkeypatch.setattr(sr.nw,'request_consultation',fake_request_consultation)
    monkeypatch.setattr(sr.nw,'run_consultation',fake_run_consultation)
    runtime=sr.ServiceRuntime(service=None)
    runtime.req=lambda r:{'origin':'user','model':'gpt-5.5','intent':'synthetic'}
    runtime.provider=lambda r:None
    s=_FakeStore({'id':'NP-fake'})
    r={'data':{'need_id':'NP-fake','snapshot':{}}}
    with pytest.raises(ValueError,match='3회 재시도'):
        runtime.step_assess(s,r)
    assert len(seen_retry_notes)==sr.ServiceRuntime.ASSESS_MAX_ATTEMPTS==3
    assert seen_retry_notes[0] is None
    assert 'Attempt 1' in seen_retry_notes[1] and 'Attempt 2' in seen_retry_notes[2]
    assert 'exact_source_quote_required' in seen_retry_notes[1]


def test_step_assess_recovers_after_a_bad_first_attempt(monkeypatch):
    from research_knowledge import service_runtime as sr
    attempts=[]
    def fake_request_consultation(s,kind,packet_id,*,snapshot,model,origin,intent):
        return {'id':'R-fake'+str(len(attempts))}
    def fake_run_consultation(s,packet_id,*,snapshot,request_id,provider,retry_note=None):
        attempts.append(retry_note)
        if len(attempts)==1:return {'status':'failed','failure_diagnostic':{'reason_code':'exact_source_quote_required'}}
        return {'status':'sufficient_for_idea_review','id':'NA-fake'}
    monkeypatch.setattr(sr.nw,'request_consultation',fake_request_consultation)
    monkeypatch.setattr(sr.nw,'run_consultation',fake_run_consultation)
    runtime=sr.ServiceRuntime(service=None)
    runtime.req=lambda r:{'origin':'user','model':'gpt-5.5','intent':'synthetic'}
    runtime.provider=lambda r:None
    s=_FakeStore({'id':'NP-fake'})
    r={'data':{'need_id':'NP-fake','snapshot':{}}}
    result=runtime.step_assess(s,r)
    assert result['next']=='finish' and len(attempts)==2


def test_step_identity_retries_then_gives_up_after_max_attempts(monkeypatch):
    from research_knowledge import service_runtime as sr
    seen_retry_notes=[]
    monkeypatch.setattr(sr.sp,'eligibility',lambda s,key:{'eligible':False,'status':'needs_source_check','reason':'fixture'})
    monkeypatch.setattr(sr.sp,'prepare',lambda s,key:{'id':'SCP-fake'})
    monkeypatch.setattr(sr.sp,'request_check',lambda s,packet_id,*,model,origin,intent:{'id':'R-fake'+str(len(seen_retry_notes))})
    def fake_run_check(s,packet_id,*,request_id,provider,retry_note=None):
        seen_retry_notes.append(retry_note)
        return {'status':'source_check_failed','failure_diagnostic':{'reason_code':'exact_source_quote_required'}}
    monkeypatch.setattr(sr.sp,'run_check',fake_run_check)
    runtime=sr.ServiceRuntime(service=None)
    runtime.req=lambda r:{'origin':'user','model':'gpt-5.5','intent':'synthetic'}
    runtime.provider=lambda r:None
    r={'data':{'papers':['P-fake'],'paper_index':0,'paper_results':[]}}
    with pytest.raises(ValueError,match='3회 재시도'):
        runtime.step_identity(None,r)
    assert len(seen_retry_notes)==runtime.IDENTITY_MAX_ATTEMPTS==3
    assert seen_retry_notes[0] is None
    assert 'Attempt 1' in seen_retry_notes[1] and 'Attempt 2' in seen_retry_notes[2]


def test_step_identity_recovers_after_a_bad_first_attempt(monkeypatch):
    from research_knowledge import service_runtime as sr
    attempts=[]
    monkeypatch.setattr(sr.sp,'eligibility',lambda s,key:{'eligible':bool(attempts),'status':'ok'})
    monkeypatch.setattr(sr.sp,'prepare',lambda s,key:{'id':'SCP-fake'})
    monkeypatch.setattr(sr.sp,'request_check',lambda s,packet_id,*,model,origin,intent:{'id':'R-fake'+str(len(attempts))})
    def fake_run_check(s,packet_id,*,request_id,provider,retry_note=None):
        attempts.append(retry_note)
        if len(attempts)==1:return {'status':'source_check_failed','failure_diagnostic':{'reason_code':'exact_source_quote_required'}}
        return {'status':'adopted'}
    monkeypatch.setattr(sr.sp,'run_check',fake_run_check)
    runtime=sr.ServiceRuntime(service=None)
    runtime.req=lambda r:{'origin':'user','model':'gpt-5.5','intent':'synthetic'}
    runtime.provider=lambda r:None
    r={'data':{'papers':['P-fake'],'paper_index':0,'paper_results':[]}}
    result=runtime.step_identity(None,r)
    assert result['next']=='context' and len(attempts)==2


def test_step_context_retries_then_gives_up_after_max_attempts(monkeypatch):
    from research_knowledge import service_runtime as sr
    seen_retry_notes=[]
    monkeypatch.setattr(sr,'_reusable_context',lambda s,paper_id:None)
    monkeypatch.setattr(sr.rc,'prepare_context',lambda s,*,paper_id,context,operation_id:{'id':'PCP-fake'})
    def fake_read_context(s,packet_id,*,request_factory,provider,retry_note=None):
        seen_retry_notes.append(retry_note)
        return {'status':'reading_failed','task_id':'T-fake'}
    monkeypatch.setattr(sr.rc,'read_context',fake_read_context)
    runtime=sr.ServiceRuntime(service=None)
    runtime.req=lambda r:{'origin':'user','model':'gpt-5.5','intent':'synthetic'}
    runtime.provider=lambda r:None
    runtime.context=lambda r:{}
    s=_FakeStore({'id':'NP-unused'},task={'T-fake':{'failure_diagnostic':{'reason_code':'exact_source_quote_required'}}})
    r={'operation_id':'op-fake','data':{'papers':['P-fake'],'paper_index':0,'paper_results':[]}}
    with pytest.raises(ValueError,match='3회 재시도'):
        runtime.step_context(s,r)
    assert len(seen_retry_notes)==runtime.CONTEXT_MAX_ATTEMPTS==3
    assert seen_retry_notes[0] is None
    assert 'Attempt 1' in seen_retry_notes[1] and 'Attempt 2' in seen_retry_notes[2]


def test_step_context_recovers_after_a_bad_first_attempt(monkeypatch):
    from research_knowledge import service_runtime as sr
    attempts=[]
    monkeypatch.setattr(sr,'_reusable_context',lambda s,paper_id:None)
    monkeypatch.setattr(sr.rc,'prepare_context',lambda s,*,paper_id,context,operation_id:{'id':'PCP-fake'})
    def fake_read_context(s,packet_id,*,request_factory,provider,retry_note=None):
        attempts.append(retry_note)
        if len(attempts)==1:return {'status':'reading_failed','task_id':'T-fake'}
        return {'status':'context_mapped_unverified','id':'PC-fake','output':{'assessment':'sufficient_context'}}
    monkeypatch.setattr(sr.rc,'read_context',fake_read_context)
    runtime=sr.ServiceRuntime(service=None)
    runtime.req=lambda r:{'origin':'user','model':'gpt-5.5','intent':'synthetic'}
    runtime.provider=lambda r:None
    runtime.context=lambda r:{}
    s=_FakeStore({'id':'NP-unused'},task={'T-fake':{'failure_diagnostic':{'reason_code':'exact_source_quote_required'}}})
    r={'operation_id':'op-fake','data':{'papers':['P-fake'],'paper_index':0,'paper_results':[]}}
    result=runtime.step_context(s,r)
    assert result['next']=='deep' and len(attempts)==2


def test_stage_failure_preserves_cost_and_does_not_retry(tmp_path):
    service,r,project,model,ledger,runtime=setup(tmp_path,bad_stage='paper_deep_reading')
    ps.grant_external(service,r['id'],note='Synthetic')
    failed=ps.advance(service,r['id'],runtime)
    assert failed['status']=='failed' and project.all('provider_output')
    before=len(model.calls);ps.advance(service,r['id'],runtime);assert len(model.calls)==before
    assert ledger.all('paper_spend')
    with pytest.raises(ValueError):ps.resume(service,r['id'],note='Do not silently retry')


def test_search_prepare_records_keep_the_observations_own_id(tmp_path):
    """spec['observations'] ids are already 'O-'-prefixed (see paper_request_editor.create_request);
    re-prefixing them here produced 'O-O-...' ids that only this one reading_value_context
    ever saw, so a model citing the natural, single-prefixed id it was given everywhere
    else failed 'Reading value cites unknown or duplicate context records' through no fault
    of its own."""
    service,_,project,model,ledger,runtime=setup(tmp_path)
    bare=spec('retrieval');bare.pop('paper_ids')
    r=ps.start(service,bare,intent='Synthetic workflow request only',request_key='request-bare')
    r=ps.grant_external(service,r['id'],note='Synthetic')
    lookup=runtime.step_lookup(project,r)
    assert lookup['next']=='search_prepare'
    r={**r,'data':lookup['data']}
    result=runtime.step_search_prepare(project,r)
    w=project.get('search_workflow',result['data']['search_id'])
    p=project.get('search_query_packet',w['packet_id'])
    ids={row['id'] for row in p['reading_value_context']['records']}
    assert 'O-fixture' in ids
    assert 'O-O-fixture' not in ids


def test_budget_pause_happens_before_call_and_resume_keeps_operation(tmp_path):
    service,r,project,model,ledger,runtime=setup(tmp_path)
    configure(ledger,per_request_krw=1)
    ps.grant_external(service,r['id'],note='Synthetic')
    blocked=ps.advance(service,r['id'],runtime)
    assert blocked['status']=='needs_budget' and not model.calls,blocked['reason']
    assert not ledger.all('paper_spend')
    configure(ledger,per_request_krw=700)
    ps.resume(service,r['id'],note='Synthetic authorized test budget restored')
    done=ps.advance(service,r['id'],runtime)
    assert done['status']=='awaiting_review' and done['operation_id']==r['operation_id']


def test_mid_workflow_budget_pause_resumes_without_already_attempted_error(tmp_path):
    """A budget pause mid-way through the live search workflow (after query generation
    already settled, before screening) must not leave the inner search_workflow stuck
    on its one-shot "already attempted" guard once the cap is restored and resumed -
    the earlier, settled call must never be repeated, but the never-made next call
    must be retryable."""
    from test_search_workflow import crossref,repository
    service=Store(tmp_path/'service');request=spec('search-flow');request.pop('paper_ids')
    r=ps.start(service,request,intent='Synthetic bounded search');model=Model();ledger=Store(tmp_path/'ledger')
    transports={'crossref':crossref,'arxiv':repository,'pdf':lambda url:b'Not a PDF'}
    runtime=ServiceRuntime(service,lambda operation:PolicyProvider(model,PaperBudget(operation,ledger=ledger),max_input_bytes=200000),transports=transports)
    ps.grant_external(service,r['id'],note='Synthetic transport only')
    ps.advance(service,r['id'],runtime,max_steps=4)
    assert len(model.calls)==1 and model.calls[0]['name']=='research_query_generation'
    settled=next(row for row in ledger.all('paper_spend') if row['stage']=='research_query_generation')
    configure(ledger,per_request_krw=int(float(settled['actual_krw']))+1)
    blocked=ps.advance(service,r['id'],runtime)
    assert blocked['status']=='needs_budget' and len(model.calls)==1,blocked['reason']
    configure(ledger,per_request_krw=700)
    ps.resume(service,r['id'],note='Synthetic authorized test budget restored')
    done=ps.advance(service,r['id'],runtime)
    assert done['status']=='no_sources',done['reason']
    assert len(model.calls)==2 and model.calls[1]['name']=='research_candidate_screening'
    assert len({row['stage'] for row in ledger.all('paper_spend')})==2


def test_missing_context_has_no_provider_and_cannot_overwrite_confirmed_fields(tmp_path):
    service=Store(tmp_path/'service');r=ps.start(service,{'project_name':'new','question':'Question'},intent='Synthetic')
    assert r['status']=='needs_context' and 'axis' in r['missing_fields']
    class Never:
        def external(self,*args):raise AssertionError('No execution while context missing')
    assert ps.advance(service,r['id'],Never())['status']=='needs_context'
    with pytest.raises(ValueError):ps.supply_context(service,r['id'],{'question':'Different'},note='No silent context replacement')


def test_request_deduplication_project_isolation_and_interrupted_claim(tmp_path):
    service=Store(tmp_path/'service');a=ps.start(service,spec('A'),intent='Synthetic',request_key='same')
    assert ps.start(service,spec('A'),intent='Synthetic',request_key='same')['id']==a['id']
    with pytest.raises(ValueError):ps.start(service,spec('B'),intent='Synthetic',request_key='same')
    b=ps.start(service,spec('B'),intent='Synthetic')
    assert ps.project_store(service,a).root!=ps.project_store(service,b).root
    class Crash:
        def external(self,*args):return False
        def execute(self,*args):raise KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):ps.advance(service,a['id'],Crash())
    assert ps.checked(service,a['id'])['status']=='running'
    assert ps.advance(service,a['id'],Crash())['status']=='running'
    recovered=ps.recover_uncertain(service,a['id'],note='Inspect receipts before any new request')
    assert recovered['status']=='needs_recovery'
    with pytest.raises(ValueError):ps.resume(service,a['id'],note='Cannot auto retry uncertain cost')


def test_changed_source_blocks_review_before_wiki_apply(tmp_path):
    service,r,project,model,ledger,runtime=setup(tmp_path);ps.grant_external(service,r['id'],note='Synthetic')
    assert ps.advance(service,r['id'],runtime)['status']=='awaiting_review'
    e=project.get('evidence','E-method');e['text']+=' Changed after review';project.put('evidence',e)
    with pytest.raises(ValueError):ps.review(service,r['id'],decision='approve',note='Must not apply stale sources',runtime=runtime)
    assert not project.all('wiki_head')
    assert ps.review(service,r['id'],decision='reject',note='Discard stale proposal',runtime=runtime)['status']=='rejected'


def test_axis_changed_after_review_card_shown_still_blocks_approval(tmp_path):
    """check_review no longer recomputes and byte-compares the whole displayed review card against
    a fresh one (fragile: any incidental difference in how a field gets re-derived would false-positive
    on an otherwise-unchanged review); axis identity is checked explicitly instead, so a real axis
    change between display and approval must still be caught, not silently let through."""
    from research_knowledge import axis_scope as ax
    service,r,project,model,ledger,runtime=setup(tmp_path);ps.grant_external(service,r['id'],note='Synthetic')
    waiting=ps.advance(service,r['id'],runtime);assert waiting['status']=='awaiting_review'
    old=ax.checked(project,waiting['data']['axis_id']);new_spec=deepcopy(old['spec']);new_spec['experiment_revision']='changed-v2'
    ax.register(project,spec=new_spec,parent_scope_id=old['id'])
    with pytest.raises(ValueError):ps.review(service,r['id'],decision='approve',note='Must not apply after axis moved',runtime=runtime)
    assert not project.all('wiki_head')
    assert ps.review(service,r['id'],decision='reject',note='Discard stale proposal',runtime=runtime)['status']=='rejected'


def test_bounded_advance_resume_does_not_repeat_finished_stages(tmp_path):
    service,r,project,model,ledger,runtime=setup(tmp_path);ps.grant_external(service,r['id'],note='Synthetic')
    paused=ps.advance(service,r['id'],runtime,max_steps=4)
    assert paused['status']=='paused';before=len(model.calls)
    ps.resume(service,r['id'],note='Continue exact same operation')
    assert ps.advance(service,r['id'],runtime)['status']=='awaiting_review'
    assert before==1 and len(model.calls)==8


def test_monitor_report_does_not_change_pending_retrieval_scope(tmp_path):
    from research_knowledge.need_workflow import check_need
    service,r,project,model,ledger,runtime=setup(tmp_path)
    paused=ps.advance(service,r['id'],runtime,max_steps=1)
    before=project.all('knowledge_binding')
    ps.report(service,r['id'])
    assert project.all('knowledge_binding')==before and not project.all('paper_request_summary')
    check_need(project,paused['data']['need_id'],paused['data']['snapshot'])
    assert not model.calls


def test_axis_changes_after_pause_require_recheck_before_call(tmp_path):
    from research_knowledge import axis_scope as ax
    service,r,project,model,ledger,runtime=setup(tmp_path)
    ps.grant_external(service,r['id'],note='Synthetic')
    paused=ps.advance(service,r['id'],runtime,max_steps=1)
    old=ax.checked(project,paused['data']['axis_id']);spec=deepcopy(old['spec']);spec['experiment_revision']='changed-v2'
    ax.register(project,spec=spec,parent_scope_id=old['id'])
    ps.resume(service,r['id'],note='Continue only if scope current')
    stopped=ps.advance(service,r['id'],runtime)
    assert stopped['status']=='needs_recheck' and not model.calls


@pytest.mark.parametrize('mode',['no_candidates','download_unavailable'])
def test_live_search_bindings_have_bounded_non_success_paths(tmp_path,mode):
    from test_search_workflow import crossref,repository
    service=Store(tmp_path/'service');request=spec('search-flow');request.pop('paper_ids')
    r=ps.start(service,request,intent='Synthetic bounded search');model=Model();ledger=Store(tmp_path/'ledger')
    transports={'crossref':(lambda url:{'message':{'items':[]}}) if mode=='no_candidates' else crossref,
                'arxiv':(lambda url:b'<feed xmlns="http://www.w3.org/2005/Atom"></feed>') if mode=='no_candidates' else repository,
                'pdf':lambda url:b'Not a PDF'}
    runtime=ServiceRuntime(service,lambda operation:PolicyProvider(model,PaperBudget(operation,ledger=ledger),max_input_bytes=200000),transports=transports)
    ps.grant_external(service,r['id'],note='Synthetic transport only')
    done=ps.advance(service,r['id'],runtime)
    assert done['status']=='no_sources',done['reason']
    assert len(model.calls)==(1 if mode=='no_candidates' else 2)
    project=ps.project_store(service,r)
    assert not project.all('paper_context') and not project.all('experiment_plan')
    before=len(model.calls);ps.advance(service,r['id'],runtime);assert len(model.calls)==before


def test_status_and_context_commands_work_without_credentials(tmp_path,capsys):
    from research_knowledge.cli import main
    service=Store(tmp_path/'service');ledger=tmp_path/'ledger';file=tmp_path/'request.json'
    file.write_text(json.dumps({'project_name':'New topic','question':'What source conditions matter?'}),encoding='utf-8')
    prefix=['--data',str(service.root),'--policy-ledger',str(ledger)]
    assert main(prefix+['paper-start','--spec',str(file),'--intent','Synthetic'])==0
    capsys.readouterr();r=service.all('paper_run')[0];assert r['status']=='needs_context'
    assert main(prefix+['paper-show',r['id']])==0
    assert r['id'] in capsys.readouterr().out
    assert not Store(ledger).all('paper_spend')


def test_independent_runtime_instance_continues_without_replaying_calls(tmp_path):
    service,r,project,model,ledger,runtime=setup(tmp_path);ps.grant_external(service,r['id'],note='Synthetic')
    paused=ps.advance(service,r['id'],runtime,max_steps=4);assert len(model.calls)==1
    other_model=Model();other=ServiceRuntime(Store(service.root),lambda operation:PolicyProvider(other_model,PaperBudget(operation,ledger=ledger),max_input_bytes=200000))
    ps.resume(service,r['id'],note='Resume exact persisted next stage')
    done=ps.advance(Store(service.root),r['id'],other)
    assert done['status']=='awaiting_review' and len(other_model.calls)==7
    assert [c['name'] for c in other_model.calls].count('paper_context_mapping')==0


def test_missing_usage_stops_next_call_even_when_budget_is_large(tmp_path):
    service,r,project,model,ledger,runtime=setup(tmp_path);original=model.json_call
    def incomplete(**kw):
        out,usage=original(**kw)
        if kw['name']=='experiment_insight_extraction':
            usage.pop('input_tokens_details',None);model.last_usage=usage
        return out,usage
    model.json_call=incomplete
    ps.grant_external(service,r['id'],note='Synthetic')
    stopped=ps.advance(service,r['id'],runtime)
    assert stopped['status']=='needs_budget' and len(model.calls)==3
    assert any(x['status']=='unknown' for x in ledger.all('paper_spend'))
    ps.resume(service,r['id'],note='Unresolved usage must still block')
    assert ps.advance(service,r['id'],runtime)['status']=='needs_budget' and len(model.calls)==3


def test_public_search_to_identity_read_plan_and_wiki_review_without_manual_handoffs(tmp_path):
    import pymupdf
    from test_search_workflow import crossref,repository
    service=Store(tmp_path/'service');request=spec('public-search');request.pop('paper_ids')
    r=ps.start(service,request,intent='Synthetic public-source workflow')
    model=Model();ledger=Store(tmp_path/'ledger')
    def pdf(url):
        d=pymupdf.open();page=d.new_page()
        for i,a in enumerate(['problem','method','results','assumptions','limitations','figures_tables']):
            page.insert_text((35,50+i*65),a+': Synthetic public source mechanism and declared applicability only.',fontsize=10)
        raw=d.tobytes();d.close();return raw
    runtime=ServiceRuntime(service,lambda op:PolicyProvider(model,PaperBudget(op,ledger=ledger),max_input_bytes=200000),
        transports={'crossref':crossref,'arxiv':repository,'pdf':pdf})
    ps.grant_external(service,r['id'],note='Synthetic transport and model; no actual external calls')
    result=ps.advance(service,r['id'],runtime)
    assert result['status']=='awaiting_review',result['reason']
    project=ps.project_store(service,r)
    assert project.all('oa_acquisition') and project.all('paper_source_assessment')
    assert [c['name'] for c in model.calls].count('paper_source_identity')==1
    assert not project.all('wiki_head') and not project.all('audit_result')
    output=ps.report(service,r['id']);text=Path(output['report']).read_text(encoding='utf-8')
    assert '사용자가 검토할 변경안' in text and '실제 논문 근거' in text
    runtime.check_review(result)


def test_new_run_or_attachment_selection_cannot_reset_same_question_budget(tmp_path):
    service=Store(tmp_path/'service');request=spec('same-question')
    a=ps.start(service,request,intent='Synthetic',request_key='a')
    assert ps.start(service,request,intent='Synthetic duplicate')['id']==a['id']
    next_request=deepcopy(request);next_request.pop('paper_ids')
    b=ps.start(service,next_request,intent='Same context, different source-selection entry')
    assert a['id']!=b['id'] and a['operation_id']==b['operation_id']
    changed=deepcopy(next_request);changed['execution_conditions']['evaluation']='new-v2'
    c=ps.start(service,changed,intent='New explicitly declared context')
    assert c['operation_id']!=a['operation_id']


def test_late_worker_cannot_overwrite_recovery_decision(tmp_path):
    service=Store(tmp_path/'service');r=ps.start(service,spec('concurrent'),intent='Synthetic')
    calls=[]
    class Late:
        def external(self,*args):return False
        def execute(self,*args):
            calls.append('one action')
            ps.recover_uncertain(service,r['id'],note='Newer recovery decision wins')
            return {'stop':'no_sources','reason':'Late result must not overwrite recovery'}
    result=ps.advance(service,r['id'],Late())
    assert result['status']=='needs_recovery' and calls==['one action']
    assert ps.advance(service,r['id'],Late())['status']=='needs_recovery' and len(calls)==1


def test_prior_measurement_conditions_are_bound_and_new_lookup_scope_needs_approval(tmp_path):
    from research_knowledge.round_memory import bind_knowledge
    service,r,project,model,ledger,runtime=setup(tmp_path)
    observation={'id':'EM-prior','project_id':r['project_id'],'status':'recorded','observation':r['spec']['question'],
        'metrics':{'score':0.5},'conditions':{'evaluation':'different-v0','context':'retrieval'},
        'verification':'synthetic prior measurement','source_provenance':'fixture://prior'}
    project.put('experiment_memory',observation);bind_knowledge(project,r['project_id'],'experiment_memory',observation['id'])
    ps.grant_external(service,r['id'],note='Synthetic initial request scope before lookup')
    pending=ps.advance(service,r['id'],runtime)
    assert pending['status']=='awaiting_external_approval' and not model.calls
    assert pending['data']['context_review_ids']
    review=project.get('context_review',pending['data']['context_review_ids'][0])
    assert review['comparison']['changed']==['evaluation']
    # New derived private context is not silently covered by the earlier grant.
    ps.grant_external(service,r['id'],note='Synthetic user confirms displayed retrieved-project context')
    observation['conditions']['evaluation']='modified-again';project.put('experiment_memory',observation)
    stopped=ps.advance(service,r['id'],runtime)
    assert stopped['status']=='needs_recheck' and not model.calls


def test_select_plan_routes_to_synthesize_only_with_two_distinct_papers(tmp_path):
    runtime=ServiceRuntime(service=Store(tmp_path/'service'))
    one_paper={'data':{'kept':[{'paper_id':'PA','idea_key':'K1'}],'paper_results':[]}}
    two_papers={'data':{'kept':[{'paper_id':'PA','idea_key':'K1'},{'paper_id':'PB','idea_key':'K2'}],'paper_results':[]}}
    assert runtime.step_select_plan(None,one_paper)['next']=='change'
    assert runtime.step_select_plan(None,two_papers)['next']=='synthesize'


def test_synthesize_stage_merges_approved_cross_paper_idea_into_kept(tmp_path):
    import research_knowledge.synthesis as syn
    ledger=Store(tmp_path/'ledger');op='OP-1'
    model=type('M',(),{'model':'gpt-5.5'})()
    provider=PolicyProvider(model,PaperBudget(op,ledger=ledger),max_input_bytes=200000)
    runtime=ServiceRuntime(Store(tmp_path/'service'),lambda key:provider)
    runtime._providers[op]=provider
    choices=[{'paper_id':'PA','bundle_id':'B-A','idea_key':'KA','idea':{'id':'IA'},'candidate_id':'C-A'},
             {'paper_id':'PB','bundle_id':'B-B','idea_key':'KB','idea':{'id':'IB'},'candidate_id':'C-B'}]
    r={'project_id':'P1','operation_id':op,'external_grant':{'model':'gpt-5.5','note':'fixture'},
       'data':{'context':{'project_id':'P1','round_id':'r1','experiment_id':'e1','question':'Q'},'kept':choices}}
    syn_prepare_corpus=syn.prepare_corpus;syn_request=syn.request_synthesis;syn_synth=syn.synthesize;syn_review=syn.review_synthesis
    try:
        syn.prepare_corpus=lambda s,*,context,papers:{'id':'PC-1'}
        syn.request_synthesis=lambda s,cid,**kw:{'id':'REQ-1'}
        syn.synthesize=lambda s,cid,*,request_id,provider:{'id':'PS-1','status':'draft_synthesis',
            'output':{'ideas':[{'id':'IM','paper_basis':[{'paper_id':'PA'},{'paper_id':'PB'}],'origin':'multi_source'}]}}
        syn.review_synthesis=lambda s,sid,*,request_id,provider:{'id':'PS-1','status':'reviewed_synthesis',
            'review_output':{'idea_reviews':[{'idea_id':'IM','verdict':'keep'}]}}
        import research_knowledge.insights as ins_module
        real_check_bundle=ins_module.check_bundle
        ins_module.check_bundle=lambda s,bid:{'evidence_ids':['E-'+bid]}
        try:
            result=runtime.step_synthesize(None,r)
        finally:
            ins_module.check_bundle=real_check_bundle
    finally:
        syn.prepare_corpus,syn.request_synthesis,syn.synthesize,syn.review_synthesis=syn_prepare_corpus,syn_request,syn_synth,syn_review
    assert result['next']=='change'
    added=result['data']['kept']
    assert len(added)==3 and {i['idea_key'] for i in added}=={'KA','KB','PS-1:IM'}
    new=next(i for i in added if i['idea_key']=='PS-1:IM')
    assert new['synthesis_origin']=='multi_source' and new['paper_id']=='PA'


def test_synthesize_stage_falls_back_to_change_when_synthesis_incomplete(tmp_path):
    import research_knowledge.synthesis as syn
    ledger=Store(tmp_path/'ledger');op='OP-2'
    model=type('M',(),{'model':'gpt-5.5'})()
    provider=PolicyProvider(model,PaperBudget(op,ledger=ledger),max_input_bytes=200000)
    runtime=ServiceRuntime(Store(tmp_path/'service'),lambda key:provider)
    runtime._providers[op]=provider
    choices=[{'paper_id':'PA','bundle_id':'B-A','idea_key':'KA','idea':{'id':'IA'},'candidate_id':'C-A'},
             {'paper_id':'PB','bundle_id':'B-B','idea_key':'KB','idea':{'id':'IB'},'candidate_id':'C-B'}]
    r={'project_id':'P1','operation_id':op,'external_grant':{'model':'gpt-5.5','note':'fixture'},
       'data':{'context':{'project_id':'P1','round_id':'r1','experiment_id':'e1','question':'Q'},'kept':choices}}
    import research_knowledge.insights as ins_module
    real_check_bundle=ins_module.check_bundle
    syn_prepare_corpus=syn.prepare_corpus;syn_request=syn.request_synthesis;syn_synth=syn.synthesize
    try:
        ins_module.check_bundle=lambda s,bid:{'evidence_ids':['E-'+bid]}
        syn.prepare_corpus=lambda s,*,context,papers:{'id':'PC-1'}
        syn.request_synthesis=lambda s,cid,**kw:{'id':'REQ-1'}
        syn.synthesize=lambda s,cid,*,request_id,provider:{'id':'PS-1','status':'synthesis_failed'}
        result=runtime.step_synthesize(None,r)
    finally:
        ins_module.check_bundle=real_check_bundle
        syn.prepare_corpus,syn.request_synthesis,syn.synthesize=syn_prepare_corpus,syn_request,syn_synth
    assert result['next']=='change' and result['data']['kept']==choices


def test_host_context_drift_blocks_before_model_and_budget_appears_in_report(tmp_path):
    from pathlib import Path
    from research_knowledge.paper_budget import PaperBudget
    service,r,project,model,ledger,runtime=setup(tmp_path)
    current=deepcopy(r['spec'])
    current['experiment_id']='host-experiment'
    current['require_current_context']=True
    run=ps.start(service,current,intent='Synthetic host context')
    runtime.current_context=lambda key: deepcopy(current)
    ps.grant_external(service,run['id'],note='Synthetic')
    assert ps.advance(service,run['id'],runtime,max_steps=1)['status']=='paused'
    current['axis']['baseline_revision']='new-baseline'
    ps.resume(service,run['id'],note='Continue only if current')
    stopped=ps.advance(service,run['id'],runtime)
    assert stopped['status']=='needs_recheck' and 'axis' in stopped['reason']
    assert not model.calls
    budget=PaperBudget(run['operation_id'],ledger=ledger).report()
    path=Path(ps.report(service,run['id'],budget=budget)['report'])
    body=path.read_text(encoding='utf-8')
    assert '요청 약정액 0원 / 기본 한도 700원' in body
    assert '호출 없음' in body and '요청에 기록된 실험 조건' in body
