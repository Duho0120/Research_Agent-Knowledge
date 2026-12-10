"""Structural fixtures only. No network, real research claims, or actual API expense."""
from copy import deepcopy
import json
from pathlib import Path
import pytest
from PIL import Image
from research_knowledge.store import Store,digest
from research_knowledge import reading_context as rc,experiment_plans as ep,llm_wiki as lw,research_policy as policy
from research_knowledge.insights import prepare_insight,signature
from research_knowledge.paper_budget import PaperBudget,PolicyProvider,configure
from research_knowledge.approval import decide,ApprovalRequired
from research_knowledge.round_memory import prepare_round_context,validate_round_context,search_memory
from research_knowledge.plan_memory import record_outcome,plan_view
from research_knowledge.wiki import export_wiki

class ReadingModel:
 model='gpt-5.5';max_output_tokens=2400;last_metadata={'response_model':'gpt-5.5','service_tier':'default'};last_usage={}
 def __init__(self,decision='applicable',mutation=None):self.calls=[];self.decision=decision;self.mutation=mutation
 def json_call(self,**kw):
  self.calls.append(kw);p=json.loads(kw['content'][0]['text']);name=kw['name']
  es=p.get('paper_evidence',[]);cite=lambda e:{'evidence_id':e['id'],'quote':e['text']}
  if name=='paper_context_mapping':
   o={'aspects':[{'aspect':a,'status':'supported','summary':'Synthetic context '+a,'citations':[cite(next(e for e in es if a+':' in e['text']))]} for a in rc.ASPECTS],
    'main_argument':'Synthetic mechanism has explicit assumptions and limitations','assessment':'sufficient_context','blocking_gaps':[],'unreviewed_scope':'Fixture only; no real-paper understanding claimed'}
  elif name=='paper_deep_reading':
   o={'decision':self.decision,'mechanism':'Synthetic source-conditioned comparison','assumptions':['Same supplied evaluation conditions'],
    'task_differences':['This is a synthetic test, not a real experiment'],'support':[cite(es[0])],
    'counterevidence':[cite(es[-1])] if self.decision=='conflicting' else [],
    'blocking_gaps':['Missing source detail'] if self.decision=='needs_more_evidence' else [],
    'visual_findings':[{'evidence_id':eid,'finding':'Synthetic image observation, not a measured value'} for eid in p['required_image_ids']],
    'candidate_change':'Compare synthetic source method to supplied baseline','comparison':'Same fixture inputs','reject_if':'No source-supported benefit',
    'unreviewed_scope':'Fixture; unrelated source claims not audited'}
  elif name=='experiment_plan_generation':
   from conftest import fixture_trial_value
   ready=p['reading_gate']['status']=='ready_for_plan_review';metric=p['experiment_context']['experiment_spec']['metric']
   o={'trial_value_assessment':fixture_trial_value(es[0],observation='O-fixture',worth=ready),'paper_assessment':{'decision':'conditional_transfer' if ready else 'needs_more_evidence','why':'Synthetic application-gate result','citations':[cite(es[0])],'missing_conditions':[] if ready else ['Reading gate not ready']},
    'experiment_plan':{'decision':'propose' if ready else 'hold','motivation':'paper' if ready else 'none','paper_role':'method_source' if ready else 'applicability_guard',
     'objective':'Fixture comparison','proposed_change':'Synthetic method comparison' if ready else 'Hold paper adoption',
     'comparison':'Same fixture inputs','metric':metric,'metric_direction':'Caller supplied direction','success_rule':'Predeclare paired comparison before execution',
     'reject_rule':'Insufficient supported benefit','baseline_option':'Keep supplied fixture baseline','simpler_option':'Inspect existing evidence','no_change_option':'Keep current workflow',
     'expected_benefit':'Unmeasured fixture hypothesis','fixed_conditions':['Same fixture inputs'],'missing_prerequisites':['No actual experiment executed'],
     'unmeasured_effects':['All effectiveness unknown'],'paper_citations':[cite(es[0])],'observation_uses':[{'observation_id':p['recorded_observations'][0]['id'],'reason':'Explicitly synthetic context'}]},
    'unreviewed_scope':'Synthetic structural test, not paid LLM evidence'}
  elif name=='experiment_plan_independent_review':
   o={'verdict':'keep','reason':'Synthetic independent-review fixture; not execution approval','paper_decision_valid':True,'trial_value_valid':True,'issues':[],
    'citations':[cite(es[0])],'observation_uses':[{'observation_id':p['recorded_observations'][0]['id'],'reason':'No real outcome supplied'}],
    'recommendations':['Keep source and execution limits'],'missing_prerequisites':['No actual experiment executed'],'unreviewed_scope':'Synthetic review only'}
  elif name=='wiki_update_proposal':
   raw=next(s for s in p['sources'] if s['kind']=='paper_evidence');derived=next(s for s in p['sources'] if s['kind']=='historical_context')
   o={'title':'Synthetic question-led method knowledge','claim_changes':[],'claims':[
    {'id':'C-source','text':'Synthetic source method only','kind':'paper_statement','source_refs':[{'source_id':raw['id'],'quote':raw['text']}],'conditions':'Fixture only'},
    {'id':'C-transfer','text':'Synthetic application reasoning, unmeasured','kind':'interpretation','source_refs':[{'source_id':derived['id'],'quote':derived['text'][:120]}],'conditions':'Not empirical evidence'}],
    'retired_claims':[],'conflicts':[],'open_questions':['Actual benefit unmeasured'],'related_pages':[],'unreviewed_scope':'Synthetic content'}
  else:raise AssertionError('Unexpected stage '+name)
  if self.mutation:self.mutation(name,o)
  from conftest import fixture_wire_citations
  o=fixture_wire_citations(o,p)
  self.last_usage={'input_tokens':100,'output_tokens':100,'total_tokens':200,'input_tokens_details':{'cached_tokens':0}}
  return o,self.last_usage


def seed(root,domain='citation evaluation',decision='applicable',mutation=None,visual=False):
 s=Store(Path(root)/'store');ledger=Store(Path(root)/'synthetic-ledger');m=ReadingModel(decision,mutation);provider=PolicyProvider(m,PaperBudget('fixture:'+domain,ledger=ledger),max_input_bytes=200000)
 paper={'id':'P-context-fixture','sha256':digest(b'context-fixture'),'filename':'synthetic.pdf','original':'originals/synthetic.pdf',
  'page_count':2,'pages':[{'page':1,'text_status':'native','ocr_status':'not_needed'},{'page':2,'text_status':'native','ocr_status':'not_needed'}],'status':'extracted_unverified',
  'total_text_chars':0,'indexed_text_chars':0,'warnings':[]}
 texts={'problem':'A synthetic baseline does not verify evidence support.', 'method':'Compare a source-conditioned judgment to the same fixed baseline.',
  'results':'The synthetic demonstration reports conditional evidence only, not real improvement.',
  'assumptions':'The source and current task must share the declared evaluation assumptions.',
  'limitations':'The approach is not established outside its declared conditions; failure must be retained.',
  'figures_tables':'The synthetic diagram depicts the comparison; no measured numeric table is supplied.'}
 es=[{'id':'E-'+a,'paper_id':paper['id'],'kind':'text','page':1 if i<3 else 2,'section':a,'bbox':[0,0,100,100],'text':a+': '+text,'method':'native','quality':'synthetic_fixture','asset':None} for i,(a,text) in enumerate(texts.items())]
 paper['total_text_chars']=sum(len(e['text']) for e in es);paper['indexed_text_chars']=paper['total_text_chars']
 s.save_paper(paper,es);visuals=[]
 from conftest import qualify_fixture_source
 qualify_fixture_source(s,paper['id'])
 if visual:
  path=s.root/'assets/fixture.png';path.parent.mkdir();Image.new('RGB',(32,32),'white').save(path)
  e={'id':'E-visual','paper_id':paper['id'],'kind':'figure','page':2,'section':'figure','bbox':[0,0,32,32],'text':'Synthetic diagram caption only','method':'render','quality':'synthetic_fixture','asset':'assets/fixture.png'}
  s.put('evidence',e);visuals=[e['id']]
 c={'project_id':domain,'round_id':'r1','experiment_id':'synthetic-'+domain,'question':domain+' source method assumptions comparison',
  'objective':'Synthetic task improvement','problem':'Synthetic evidence gap','constraints':['No actual training or API calls'],
  'experiment_spec':{'metric':domain+'-supplied-metric'},'context_type':'synthetic_fixture'}
 cp=rc.prepare_context(s,paper_id=paper['id'],context=c,operation_id=provider.budget.key)
 b=prepare_insight(s,paper_id=paper['id'],context=c,evidence_ids=[e['id'] for e in es],visual_evidence_ids=visuals)
 return s,c,cp,b,m,provider


def read_context(s,cp,provider,origin='user'):
 req=rc.request_reading(s,cp['id'],kind='reading_context_packet',origin=origin,intent='Synthetic trusted-user approval; no real external calls' if origin=='user' else None)
 return req,rc.run_reading(s,cp['id'],kind='reading_context_packet',request_id=req['id'],provider=provider)


def read_both(root,**kwargs):
 s,c,cp,b,m,p=seed(root,**kwargs);req,cr=read_context(s,cp,p)
 dp=rc.prepare_deep(s,cr['id'],b['id'],reading_goal='Check the fixture mechanism, assumptions and limitations',critical_visual_ids=b['visual_evidence_ids'])
 req=rc.request_reading(s,dp['id'],kind='deep_reading_packet',origin='user',intent='Synthetic test approval')
 dr=rc.run_reading(s,dp['id'],kind='deep_reading_packet',request_id=req['id'],provider=p)
 return s,c,cp,b,m,p,cr,dp,dr


def plan_and_review(s,b,p,cr,dr):
 packet=ep.prepare_packet(s,b['id'],observations=[{'id':'O-fixture','statement':'No actual experiment measurement supplied',
  'provenance':'synthetic://fixture','verification':'synthetic_fixture'}],proposal_options=[],reading_context_id=cr['id'],deep_reading_id=dr['id'])
 req=ep.request_plan(s,packet['id'],kind='experiment_plan_packet',model=p.model,origin='user',intent='Synthetic test approval')
 plan=ep.run_plan(s,packet['id'],request_id=req['id'],provider=p);rp=ep.review_packet(s,plan['id'])
 req=ep.request_plan(s,rp['id'],kind='experiment_plan_review_packet',model=p.model,origin='user',intent='Synthetic test approval')
 review=ep.run_plan(s,rp['id'],request_id=req['id'],provider=p)
 return packet,plan,review

@pytest.mark.parametrize('domain',['forecasting','image segmentation','chemical measurement','citation evaluation'])
def test_whole_context_deep_plan_wiki_and_next_round(tmp_path,domain):
 s,c,cp,b,m,p,cr,dp,dr=read_both(tmp_path,domain=domain)
 assert cp['coverage']['complete_extracted_text_supplied'] and cr['status']=='context_mapped_unverified'
 gate=rc.application_gate(s,b['id'],context_id=cr['id'],deep_id=dr['id']);assert gate['status']=='ready_for_plan_review'
 packet,plan,review=plan_and_review(s,b,p,cr,dr)
 assert plan['output']['experiment_plan']['metric']==c['experiment_spec']['metric'] and review['output']['verdict']=='keep'
 wp=lw.prepare(s,project_id=c['project_id'],topic='source method',question=c['question'],sources=[{'kind':'evidence','id':'E-method'},{'kind':'paper_context','id':cr['id']},{'kind':'deep_reading','id':dr['id']},{'kind':'experiment_plan','id':plan['id']}])
 req=lw.request_update(s,wp['id'],model=p.model,origin='user',intent='Synthetic test approval');wc=lw.generate(s,wp['id'],request_id=req['id'],provider=p)
 pending=policy.apply_wiki(s,wc['id']);assert not pending['applied'] and not s.all('wiki_head')
 r=policy.decide_review(s,pending['review']['id'],'approve','Simulated fixture-user approval only');policy.apply_wiki(s,wc['id'],r['id'])
 outcome=record_outcome(s,plan['id'],status='not_run',note='No actual experiment',metrics={},conditions={},provenance='synthetic://not-run')
 context=prepare_round_context(s,project_id=c['project_id'],round_id='r2',question='source method assumptions comparison',constraints=['No execution'])
 kinds={h['source_kind'] for h in context['hits']+context['project_cautions']}
 assert {'paper_context','deep_reading','experiment_plan','experiment_plan_outcome','wiki_head'}<=kinds
 assert context['new_provider_calls']==0 and not context['execution_authority']
 assert not any(h['role']=='experimental_observation' for h in context['hits']+context['project_cautions'])
 assert not search_memory(s,'another-project','source method')
 export_wiki(s,tmp_path/'vault');assert list((tmp_path/'vault/paper_contexts').glob('*.md'))
 assert not s.all('execution_approval') and not s.all('audit_result')
 assert m.calls and len(p.budget.report()['calls'])==5
 # A changed source invalidates context, deep reading, plan and active wiki.
 e=s.get('evidence','E-limitations');e['text']+=' New incompatible condition.';s.put('evidence',e)
 assert not validate_round_context(s,context['id'])['sources_current']
 assert not search_memory(s,c['project_id'],'source method')
 with pytest.raises(ValueError):lw.check_revision(s,lw.head(s,wp['page_id'])['revision_id'])

@pytest.mark.parametrize('decision,expected',[('needs_more_evidence','needs_reading'),('no_transfer','no_transfer'),('conflicting','conflicting')])
def test_missing_irrelevant_and_conflicting_reading_never_adopts(tmp_path,decision,expected):
 s,c,cp,b,m,p,cr,dp,dr=read_both(tmp_path,decision=decision)
 gate=rc.application_gate(s,b['id'],context_id=cr['id'],deep_id=dr['id']);assert gate['status']==expected
 packet,plan,review=plan_and_review(s,b,p,cr,dr)
 assert plan['output']['experiment_plan']['decision']=='hold'
 assert not s.all('execution_approval')


def test_no_whole_context_cannot_be_paper_method_proposal(store,seeded):
 from test_experiment_plans import setup,output
 packet,e=setup(store,seeded);o=output(packet,e);o['paper_assessment']['decision']='conditional_transfer';o['experiment_plan'].update(motivation='paper',paper_role='method_source')
 with pytest.raises(ValueError,match='whole-context'):ep.validate_plan(o,packet,{e['id']:e})

@pytest.mark.parametrize('bad',['missing_aspect','invented_quote','false_ready','wrong_aspect'])
def test_bad_context_quarantined(tmp_path,bad):
 def mutate(name,o):
  if name!='paper_context_mapping':return
  if bad=='missing_aspect':o['aspects'].pop()
  elif bad=='invented_quote':o['aspects'][0]['citations'][0]['quote']='A source statement that was never supplied.'
  elif bad=='false_ready':o['blocking_gaps']=['Important assumptions absent']
  else:o['aspects'][0]['aspect']='method'
 s,c,cp,b,m,p=seed(tmp_path,mutation=mutate);req,cr=read_context(s,cp,p)
 assert cr['status']=='reading_failed' and s.all('provider_output')
 assert not search_memory(s,c['project_id'],'source method')
 with pytest.raises(ValueError):rc.prepare_deep(s,cr['id'],b['id'],reading_goal='Method')


def test_ocr_gap_does_not_allow_sufficient_context(tmp_path):
 s,c,cp,b,m,p=seed(tmp_path);paper=s.get('paper',cp['paper_id']);paper['pages'][1]['text_status']='needs_ocr';s.put('paper',paper)
 cp=rc.prepare_context(s,paper_id=paper['id'],context=c,operation_id=p.budget.key);req,cr=read_context(s,cp,p)
 assert cr['status']=='reading_failed'


def test_pending_permission_wrong_budget_and_changed_packet_block_before_call(tmp_path):
 s,c,cp,b,m,p=seed(tmp_path);req=rc.request_reading(s,cp['id'],kind='reading_context_packet')
 with pytest.raises(ApprovalRequired):rc.run_reading(s,cp['id'],kind='reading_context_packet',request_id=req['id'],provider=p)
 assert not m.calls
 decide(s,req['id'],approve=True,note='Synthetic user decision')
 p.budget.key='other'
 with pytest.raises(ValueError):rc.run_reading(s,cp['id'],kind='reading_context_packet',request_id=req['id'],provider=p)
 assert not m.calls


def test_budget_quote_does_not_spend_or_truncate(tmp_path):
 s,c,cp,b,m,p=seed(tmp_path);configure(p.budget.ledger,per_request_krw=1)
 before=deepcopy(cp);q=rc.quote_call(s,cp['id'],kind='reading_context_packet',provider=p)
 assert q['status']=='blocked_before_call' and not q['external_call_performed'] and not m.calls
 assert not p.budget.report()['calls'] and s.get('reading_context_packet',cp['id'])==before
 req=rc.request_reading(s,cp['id'],kind='reading_context_packet',origin='user',intent='Synthetic')
 with pytest.raises(ValueError):rc.run_reading(s,cp['id'],kind='reading_context_packet',request_id=req['id'],provider=p)
 assert not s.all('task') and s.get('request',req['id'])['usage']['calls']==0


def test_text_changes_outside_focused_bundle_invalidate_context(tmp_path):
 s,c,cp,b,m,p,cr,dp,dr=read_both(tmp_path)
 e=s.get('evidence','E-results');e['text']+=' corrected';s.put('evidence',e)
 assert rc.application_gate(s,b['id'],context_id=cr['id'],deep_id=dr['id'])['status']=='needs_reading'
 with pytest.raises(ValueError):rc.checked_context(s,cr['id'])


def test_essential_image_is_attached_and_hash_checked(tmp_path):
 s,c,cp,b,m,p,cr,dp,dr=read_both(tmp_path,visual=True)
 deepcall=next(x for x in m.calls if x['name']=='paper_deep_reading')
 assert any(x['type']=='input_image' for x in deepcall['content'])
 assert rc.application_gate(s,b['id'],context_id=cr['id'],deep_id=dr['id'])['status']=='ready_for_plan_review'
 (s.root/'assets/fixture.png').write_bytes(b'changed')
 with pytest.raises(ValueError):rc.checked_context(s,cr['id'])

@pytest.mark.parametrize('case',['invent_visual','omit_visual','invent_conflict'])
def test_unseen_or_unread_images_and_invented_conflicts_rejected(tmp_path,case):
 def mutate(name,o):
  if name!='paper_deep_reading':return
  if case=='invent_visual':o['visual_findings']=[{'evidence_id':'not-attached','finding':'Invented'}]
  elif case=='omit_visual':o['visual_findings']=[]
  else:o.update(decision='conflicting',counterevidence=[])
 s,c,cp,b,m,p,cr,dp,dr=read_both(tmp_path,visual=case=='omit_visual',mutation=mutate)
 assert dr['status']=='reading_failed'
 assert rc.application_gate(s,b['id'],context_id=cr['id'],deep_id=dr['id'])['status']=='needs_reading'


def test_other_question_cannot_borrow_readiness(tmp_path):
 s,c,cp,b,m,p,cr,dp,dr=read_both(tmp_path)
 c2=deepcopy(c);c2['question']='Other question';b2=prepare_insight(s,paper_id=b['paper_id'],context=c2,evidence_ids=b['evidence_ids'])
 assert rc.application_gate(s,b2['id'],context_id=cr['id'],deep_id=dr['id'])['status']=='needs_reading'
 with pytest.raises(ValueError):rc.prepare_deep(s,cr['id'],b2['id'],reading_goal='Other question')


def test_repeat_call_and_modified_task_not_reusable(tmp_path):
 s,c,cp,b,m,p,cr,dp,dr=read_both(tmp_path);task=s.get('task',cr['task_id'])
 with pytest.raises(ValueError):rc.run_reading(s,cp['id'],kind='reading_context_packet',request_id=task['request_id'],provider=p)
 task['output']['main_argument']='Changed';s.put('task',task)
 with pytest.raises(ValueError):rc.checked_context(s,cr['id'])


def test_next_round_reuses_context_but_requires_current_question_deep_reading(tmp_path):
 s,c,cp,b,m,p,cr,dp,dr=read_both(tmp_path)
 c2=deepcopy(c);c2.update(round_id='r2',question='A genuinely different question about source limits')
 b2=prepare_insight(s,paper_id=b['paper_id'],context=c2,evidence_ids=b['evidence_ids'])
 packet=rc.prepare_deep(s,cr['id'],b2['id'],reading_goal='Check new-question limits',operation_id='fixture:new-question')
 assert packet['context_reused_for_new_question'] and packet['context_id']==cr['id']
 p2=PolicyProvider(m,PaperBudget('fixture:new-question',ledger=p.budget.ledger),max_input_bytes=200000)
 req=rc.request_reading(s,packet['id'],kind='deep_reading_packet',origin='user',intent='Synthetic approval for new question')
 dr2=rc.run_reading(s,packet['id'],kind='deep_reading_packet',request_id=req['id'],provider=p2)
 assert rc.application_gate(s,b2['id'],context_id=cr['id'],deep_id=dr2['id'])['status']=='ready_for_plan_review'
 assert len([x for x in m.calls if x['name']=='paper_context_mapping'])==1
 with pytest.raises(ValueError):rc.prepare_deep(s,cr['id'],b['id'],reading_goal='Same question',operation_id='reset-old-budget')


def test_context_sources_beyond_focused_bundle_are_available_to_independent_review(tmp_path):
 s,c,cp,b,m,p=seed(tmp_path);req,cr=read_context(s,cp,p)
 focused=prepare_insight(s,paper_id=b['paper_id'],context=c,evidence_ids=['E-method','E-limitations'])
 dp=rc.prepare_deep(s,cr['id'],focused['id'],reading_goal='Mechanism and limits')
 req=rc.request_reading(s,dp['id'],kind='deep_reading_packet',origin='user',intent='Fixture')
 dr=rc.run_reading(s,dp['id'],kind='deep_reading_packet',request_id=req['id'],provider=p)
 packet,plan,review=plan_and_review(s,focused,p,cr,dr)
 original_ids=set(focused['evidence_ids'])
 reviewed_ids={e['id'] for e in json.loads(next(x for x in m.calls if x['name']=='experiment_plan_independent_review')['content'][0]['text'])['paper_evidence']}
 assert {'E-problem','E-results','E-assumptions'}<=reviewed_ids and reviewed_ids>original_ids
 assert plan_view(s,plan['id'])['sources_current']


def test_actual_ocr_text_is_in_whole_context_packet(store,fixture_pdf):
 from research_knowledge.ocr_runtime import configured_ocr
 from research_knowledge.extraction import extract_pdf
 from research_knowledge.approval import create_request
 runtime=Path(__file__).resolve().parents[1]/'.tools/ocr'
 if not (runtime/'Library/bin/tesseract.exe').is_file():pytest.skip('Isolated OCR unavailable')
 req=create_request(store,origin='user',operation='analyze',question='Controlled OCR reading',reason='Local real-engine check',paper_sha=digest(fixture_pdf.read_bytes()),intent='Test fixture')
 with configured_ocr(runtime):paper=extract_pdf(store,fixture_pdf,req['id'])
 context={'project_id':'ocr-fixture','round_id':'r','experiment_id':'ocr-only','question':'Read scanned methods','objective':'Source extraction','problem':'Scanned text', 'constraints':['No API']}
 cp=rc.prepare_context(store,paper_id=paper['id'],context=context,operation_id='ocr-fixture')
 assert cp['coverage']['ocr_blocks_fully_supplied']>0 and cp['coverage']['complete_extracted_text_supplied']
 assert any('SCANNED' in store.get('evidence',eid)['text'].upper() for eid in cp['text_ids'])


@pytest.mark.parametrize('attached',[False,True])
def test_context_required_visual_cannot_be_ignored_by_deep_reading(tmp_path,attached):
 def mutate(name,o):
  if name=='paper_context_mapping':next(a for a in o['aspects'] if a['aspect']=='figures_tables')['status']='needs_visual'
 s,c,cp,b,m,p,cr,dp,dr=read_both(tmp_path,visual=attached,mutation=mutate)
 gate=rc.application_gate(s,b['id'],context_id=cr['id'],deep_id=dr['id'])
 assert gate['status']==('ready_for_plan_review' if attached else 'needs_reading')
