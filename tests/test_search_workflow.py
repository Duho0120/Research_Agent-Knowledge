import json
from copy import deepcopy
import pytest
import pymupdf
from research_knowledge import search_workflow as sw
from research_knowledge.store import Store
from research_knowledge.paper_budget import PaperBudget,PolicyProvider,configure
from research_knowledge.approval import ApprovalRequired,decide


def assessment(domain='text retrieval'):
 return {'reading_value_context':{'history_coverage':'complete','questions':[{'id':'Q-current','question':domain+' evaluation reliability'}],
  'records':[{'id':'B-current','kind':'baseline','statement':'Current baseline checks only presence; limitations remain unknown','provenance':'synthetic://fixture'},
             {'id':'K-current','kind':'knowledge','statement':'Known evaluation method lacks documented applicability conditions','provenance':'synthetic://fixture'}]},'project_id':domain,'question':domain+' evaluation reliability','experiment_goal':domain+' improve evaluation',
  'knowledge_revision':'local-checked-v1','experiment_revision':'state-confirmed-v1','knowledge_status':'insufficient',
  'state_confirmed':True,'local_comparison_can_answer':False,'why_external':'Missing evaluation assumptions'}

class Model:
 model='gpt-5.5';max_output_tokens=200;last_metadata={'response_model':'gpt-5.5','service_tier':'default'}
 last_usage={};calls=0;mode='select'
 def json_call(self,**kw):
  self.calls+=1;p=json.loads(kw['content'][0]['text'])
  if kw['name']=='research_query_generation':
   o={'queries':[{'target_element':'candidate','query':p['question'],'repository_terms':['evaluation','reliability'],'role':'direct','reason':'Current need',
     'transfer_conditions':'Check task and distribution','reading_goal':'Evaluation methods and limitations'}],'limitations':['Metadata only']}
  else:
   ids=[c['id'] for c in p['candidates']];chosen=[c['id'] for c in p['candidates'] if c['id'].startswith('ARX-')][:p['max_selected']]
   if self.mode=='reject':chosen=[]
   o={'decisions':[{'candidate_id':c['id'],'material_type':'preprint' if c['id'].startswith('ARX-') else 'table_or_index',
    'relevance':'direct' if c['id'].startswith('ARX-') else 'unrelated','decision':'inspect_now' if c['id'] in chosen else 'reject',
    'reason':'Public metadata evidence only','transfer_conditions':'Verify evaluation assumptions','reading_goal':'Methods and limitations','missing_evidence':['Full-text results unreviewed']} for c in p['candidates']],
    'selected_ids':chosen,'limitations':['No full text read']}
  if kw['name']=='research_candidate_screening':
   for row in o['decisions']:
    related=row['relevance']=='direct'
    row.update(axis_relation='supports_current_axis' if related else 'unrelated_or_unclear',target_element='candidate',axis_reason='Synthetic scope mapping, not a semantic judgment')
    row['reading_value']={'verdict':'potential_gain' if related else 'not_relevant','question_id':'Q-current',
     'comparison':'method_known_other_contribution' if related else 'unknown',
     'expected_contributions':['applicability_condition'] if related else [],'delta':'Inspect missing applicability conditions' if related else 'No connection to current question',
     'context_refs':['B-current','K-current'] if related else [],'metadata_fields':['abstract'] if related else ['title'],
     'check_question':'Which applicability conditions remain unresolved?','stop_if':'Stop if all conditions duplicate existing records',
     'reason':'Synthetic metadata fixture; not actual model reasoning','claim_status':'metadata_hypothesis_not_verified'}
  if self.mode=='invent' and kw['name']!='research_query_generation':o['selected_ids']=['fake']
  if self.mode=='table' and kw['name']!='research_query_generation':
   o['decisions'][-1]['material_type']='table_or_index'
  if self.mode=='undercount' and kw['name']=='research_candidate_screening':
   o['decisions']=o['decisions'][:-1]
  if self.mode not in {'invent','table'}:
   from jsonschema import validate
   validate(o,kw['schema'])
  self.last_usage={'input_tokens':80,'output_tokens':90,'total_tokens':170,'input_tokens_details':{'cached_tokens':0}}
  return o,self.last_usage


def crossref(url):
 return {'message':{'items':[{'DOI':'10.1234/index','title':['Evaluation index table'],'type':'other','abstract':'<jats:p>Index only</jats:p>',
  'link':[{'URL':'https://internal.invalid/private.pdf','content-type':'application/pdf'}]}]}}

FEED=b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/2305.14627v1</id><title>Retrieval evaluation</title><summary>Public method abstract</summary><author><name>A</name></author></entry></feed>'''

def repository(url):return FEED

def pdf(url):
 d=pymupdf.open();p=d.new_page();p.insert_text((72,72),'Public evaluation methods and limitations. '*5);b=d.tobytes();d.close();return b


def setup(tmp_path,domain='text retrieval',origin='user'):
 store=Store(tmp_path/'knowledge');ledger=Store(tmp_path/'ledger');m=Model();b=PaperBudget('same-operation',ledger=ledger);provider=PolicyProvider(m,b)
 from conftest import explicit_axis_scope
 a=assessment(domain);a['axis_scope_id']=explicit_axis_scope(store,domain)['id']
 w=sw.prepare(store,a,operation_id=b.key,origin=origin,intent='User authorized this bounded public search' if origin=='user' else None)
 return store,w,m,provider


def ready(tmp_path):
 s,w,m,p=setup(tmp_path);w=sw.generate_queries(s,w['id'],provider=p);w=sw.discover_candidates(s,w['id'],crossref_transport=crossref,arxiv_transport=repository)
 return s,w,m,p


def test_require_resolvable_pdf_filters_candidates_before_screening(tmp_path):
 # crossref() yields a DOI- candidate whose only PDF link is a disallowed host (not
 # resolvable); repository() yields an ARX- candidate on arxiv.org (always resolvable).
 s,w,m,p=setup(tmp_path/'first');w=sw.generate_queries(s,w['id'],provider=p)
 default=sw.discover_candidates(s,w['id'],crossref_transport=crossref,arxiv_transport=repository)
 assert any(c.startswith('DOI-') for c in default['candidate_ids'])
 assert any(c.startswith('ARX-') for c in default['candidate_ids'])

 s2,w2,m2,p2=setup(tmp_path/'second');w2=sw.generate_queries(s2,w2['id'],provider=p2)
 filtered=sw.discover_candidates(s2,w2['id'],crossref_transport=crossref,arxiv_transport=repository,require_resolvable_pdf=True)
 assert not any(c.startswith('DOI-') for c in filtered['candidate_ids'])
 assert any(c.startswith('ARX-') for c in filtered['candidate_ids'])
 assert filtered['status']=='candidates_ready'
 # The excluded candidate is never registered as a literature pointer either: it was
 # never "found" as a usable candidate in this experimental mode.
 assert len(s2.all('literature_note'))==1

def crossref_no_term_match(url):
 return {'message':{'items':[{'DOI':'10.1234/unrelated','title':['Completely unrelated topic'],'type':'other',
  'abstract':'<jats:p>Nothing about the current question at all</jats:p>'}]}}

FEED_NO_MATCH=b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/2305.14628v1</id><title>Totally unrelated subject</title><summary>Also nothing in common</summary><author><name>A</name></author></entry></feed>'''

def repository_no_term_match(url):return FEED_NO_MATCH


def test_keyword_prefilter_excludes_a_candidate_with_no_term_match(tmp_path):
 # crossref() yields a candidate whose title/abstract shares no word with the generated
 # repository_terms (['evaluation','reliability']); repository() yields one that does.
 s,w,m,p=setup(tmp_path);w=sw.generate_queries(s,w['id'],provider=p)
 w=sw.discover_candidates(s,w['id'],crossref_transport=crossref_no_term_match,arxiv_transport=repository)
 assert not any(c.startswith('DOI-') for c in w['candidate_ids'])
 assert any(c.startswith('ARX-') for c in w['candidate_ids'])
 excluded=[n for n in s.all('literature_note') if 'Excluded before screening' in n['possible_uses'][0]]
 assert len(excluded)==1 and excluded[0]['source_id'].startswith('DOI-')


def test_keyword_prefilter_falls_back_to_unfiltered_when_nothing_would_survive(tmp_path):
 # Neither candidate matches any generated term; filtering down to zero is treated as the
 # term set not fitting this batch, so screening proceeds on the unfiltered set instead.
 s,w,m,p=setup(tmp_path);w=sw.generate_queries(s,w['id'],provider=p)
 w=sw.discover_candidates(s,w['id'],crossref_transport=crossref_no_term_match,arxiv_transport=repository_no_term_match)
 assert any(c.startswith('DOI-') for c in w['candidate_ids'])
 assert any(c.startswith('ARX-') for c in w['candidate_ids'])
 assert not [n for n in s.all('literature_note') if 'Excluded before screening' in n['possible_uses'][0]]


@pytest.mark.parametrize('domain',['Bike model selection','image segmentation','protein folding','language citations'])
def test_question_driven_pipeline_is_not_subject_specific(tmp_path,domain):
 s,w,m,p=setup(tmp_path,domain);w=sw.generate_queries(s,w['id'],provider=p)
 w=sw.discover_candidates(s,w['id'],crossref_transport=crossref,arxiv_transport=repository)
 assert w['queries'][0]['query'].startswith(domain)
 w=sw.screen(s,w['id'],provider=p);w=sw.acquire_selected(s,w['id'],loader=pdf)
 assert w['status']=='reading_handoff_ready' and m.calls==2 and w['pdf_attempts']==1
 assert len(w['handoffs'])==1 and not w['handoffs'][0]['full_text_read']
 assert w['handoffs'][0]['status']=='extracted_not_semantically_read'
 assert all(n['reading_level']=='metadata_only' for n in s.all('literature_note'))
 assert not s.all('experiment_plan') and not s.all('wiki_head') and not w['execution_authority']
 assert len(p.budget.report()['calls'])==2 and p.budget.report()['unknown_calls']==0
 with pytest.raises(ValueError):sw.acquire_selected(s,w['id'],loader=pdf)


def test_agent_cannot_self_approve(tmp_path):
 s,w,m,p=setup(tmp_path,origin='agent')
 with pytest.raises(ApprovalRequired):sw.generate_queries(s,w['id'],provider=p)
 assert m.calls==0
 decide(s,w['query_request_id'],approve=True,note='User approves bounded public flow')
 assert sw.generate_queries(s,w['id'],provider=p)['status']=='queries_ready'
 with pytest.raises(ValueError):sw.generate_queries(s,w['id'],provider=p)

@pytest.mark.parametrize('field,value',[('knowledge_status','sufficient'),('knowledge_status','unknown'),('state_confirmed',False),('local_comparison_can_answer',True)])
def test_need_gate_prevents_unnecessary_research(tmp_path,field,value):
 a=assessment();a[field]=value
 with pytest.raises(ValueError):sw.prepare(Store(tmp_path),a,operation_id='op',origin='user',intent='go')


def test_changed_packet_and_changed_queries_block_network(tmp_path):
 s,w,m,p=setup(tmp_path);packet=s.get('search_query_packet',w['packet_id']);packet['question']='changed';s.put('search_query_packet',packet)
 with pytest.raises(ValueError):sw.generate_queries(s,w['id'],provider=p)
 assert m.calls==0


def test_changed_task_not_authorized(tmp_path):
 s,w,m,p=setup(tmp_path);w=sw.generate_queries(s,w['id'],provider=p);t=s.get('task',w['query_task_id']);t['output']['queries'][0]['query']='new question';s.put('task',t)
 with pytest.raises(ValueError):sw.discover_candidates(s,w['id'],crossref_transport=crossref,arxiv_transport=repository)
 assert not s.all('discovery')


def test_crossref_failure_still_uses_public_repository(tmp_path):
 s,w,m,p=setup(tmp_path);w=sw.generate_queries(s,w['id'],provider=p)
 def fail(url):raise TimeoutError('public service unavailable')
 w=sw.discover_candidates(s,w['id'],crossref_transport=fail,arxiv_transport=repository)
 assert {d['source']:d['status'] for d in s.all('discovery')}=={'crossref':'failed','arxiv':'completed'}
 assert len(w['candidate_ids'])==1
 with pytest.raises(ValueError):sw.discover_candidates(s,w['id'],crossref_transport=fail,arxiv_transport=repository)


def test_empty_results_stop_without_second_paid_call(tmp_path):
 s,w,m,p=setup(tmp_path);w=sw.generate_queries(s,w['id'],provider=p)
 w=sw.discover_candidates(s,w['id'],crossref_transport=lambda u:{'message':{'items':[]}},arxiv_transport=lambda u:b'<feed xmlns="http://www.w3.org/2005/Atom"/>')
 assert w['status']=='hold_no_candidates'
 with pytest.raises(ValueError):sw.screen(s,w['id'],provider=p)
 assert m.calls==1

@pytest.mark.parametrize('mode',['invent','table'])
def test_invalid_screen_quarantines_output_and_does_not_acquire(tmp_path,mode):
 s,w,m,p=ready(tmp_path);m.mode=mode;w=sw.screen(s,w['id'],provider=p)
 assert w['status']=='screening_failed' and not s.all('oa_acquisition')


def test_invalid_screen_retries_up_to_the_bound_then_gives_up(tmp_path):
 """A structurally-invalid decision (bad citation, mislabeled candidate) is the model's own
 mistake, not a genuine screening verdict - it must get bounded, visible retries, feeding
 back the rejection, before giving up as 'screening_failed'."""
 s,w,m,p=ready(tmp_path);m.mode='invent'
 w=sw.screen(s,w['id'],provider=p)
 assert w['status']=='screening_failed'
 assert m.calls==1+sw.SCREEN_MAX_ATTEMPTS  # 1 query_generation (via ready()) + bounded screen attempts


def test_invalid_screen_recovers_after_a_bad_first_attempt(tmp_path):
 s,w,m,p=ready(tmp_path)
 original=type(m).json_call;attempts=[]
 def flaky(self,**kw):
  if kw['name']=='research_candidate_screening' and len(attempts)==0:
   attempts.append(1);self.calls+=1
   return {'decisions':[],'selected_ids':['not-a-real-candidate'],'limitations':[]},{'input_tokens':1,'output_tokens':1,'total_tokens':2}
  return original(self,**kw)
 m.json_call=flaky.__get__(m,type(m))
 w=sw.screen(s,w['id'],provider=p)
 assert w['status']=='screened'
 assert m.calls==3  # 1 query_generation + 1 failed screen attempt + 1 recovered screen attempt


def test_reject_all_holds_no_synthetic_insight(tmp_path):
 s,w,m,p=ready(tmp_path);m.mode='reject';w=sw.screen(s,w['id'],provider=p);w=sw.acquire_selected(s,w['id'],loader=pdf)
 assert w['status']=='hold_no_usable_full_text' and w['pdf_attempts']==0 and not s.all('paper')


def test_changed_candidate_blocks_paid_screening(tmp_path):
 s,w,m,p=ready(tmp_path);c=s.get('candidate',w['candidate_ids'][0]);c['title']='changed';s.put('candidate',c)
 with pytest.raises(ValueError):sw.screen(s,w['id'],provider=p)
 assert m.calls==1


def test_dropping_one_candidate_is_a_diagnosable_rejection_not_a_schema_crash(tmp_path):
 # The schema no longer forces an exact-count array (minItems==maxItems==len(ids)); a response
 # missing one candidate is still schema-valid JSON, so the call itself succeeds and the output
 # is preserved for inspection, while screen()'s own set-equality check still rejects it clearly.
 s,w,m,p=ready(tmp_path);m.mode='undercount';w=sw.screen(s,w['id'],provider=p)
 assert w['status']=='screening_failed' and not s.all('oa_acquisition')
 assert s.all('provider_output')
 with pytest.raises(ValueError):sw.acquire_selected(s,w['id'],loader=pdf)


def test_budget_blocks_before_provider_and_uses_same_operation(tmp_path):
 s,w,m,p=setup(tmp_path);configure(p.budget.ledger,per_request_krw=1)
 with pytest.raises(ValueError):sw.generate_queries(s,w['id'],provider=p)
 assert m.calls==0 and not s.all('task')
 s,w,m,p=setup(tmp_path/'other');p.budget.key='wrong-operation'
 with pytest.raises(ValueError):sw.generate_queries(s,w['id'],provider=p)
 assert m.calls==0


def test_pdf_failure_retains_metadata_and_no_retry(tmp_path):
 s,w,m,p=ready(tmp_path);w=sw.screen(s,w['id'],provider=p);calls=[]
 def fail(url):calls.append(url);raise TimeoutError()
 w=sw.acquire_selected(s,w['id'],loader=fail)
 assert w['status']=='hold_no_usable_full_text' and len(calls)==1 and w['unavailable']
 assert not s.all('paper') and len(s.all('literature_note'))==3
 # The discovery-time placeholder note for the selected candidate is refined with the
 # real screening reason/reading goal once acquisition is known to have failed, so the
 # graph can show something more specific than "metadata screening pending".
 selected=w['selected_ids'][0]
 notes=[n for n in s.all('literature_note') if n['source_kind']=='candidate' and n['source_id']==selected]
 assert len(notes)==2
 latest=max(notes,key=lambda n:n['created_at'])
 assert latest['possible_uses']==['Public metadata evidence only'] and latest['open_questions']==['Methods and limitations']


def test_unsafe_pdf_link_never_fetched_and_arxiv_error_feed_fails(tmp_path):
 assert sw.pdf_options({'public_pdf_links':['https://127.0.0.1/private.pdf','http://jmlr.org/x.pdf']})==[]
 s,w,m,p=setup(tmp_path);w=sw.generate_queries(s,w['id'],provider=p)
 w=sw.discover_candidates(s,w['id'],crossref_transport=crossref,arxiv_transport=lambda u:b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/api/errors#bad_query</id></entry></feed>')
 assert next(d for d in s.all('discovery') if d['source']=='arxiv')['status']=='failed'
