"""Offline contract tests, not a real-LLM relevance/novelty benchmark."""
from copy import deepcopy
import json
import pytest
from research_knowledge import screening_value as rv,search_workflow as sw
from research_knowledge.research_policy import seal
from test_search_workflow import assessment,setup,ready,pdf,crossref,repository

def value(**kw):
 v={'verdict':'potential_gain','question_id':'Q-current','comparison':'additional_contribution',
    'expected_contributions':['evaluation_method'],'delta':'A new evaluation condition missing from supplied baseline',
    'context_refs':['B-current'],'metadata_fields':['abstract'],'check_question':'Does the method address the unresolved evaluation condition?',
    'stop_if':'Stop if the relevant condition is already covered','reason':'Scripted fixture, not LLM understanding',
    'claim_status':'metadata_hypothesis_not_verified'}
 v.update(kw);return v

def candidate():return {'id':'C','title':'A related method','abstract':'An evaluation method with explicit applicability conditions'}

@pytest.mark.parametrize('domain',['forecasting','image segmentation','protein folding','battery ageing'])
def test_question_specific_context_without_topic_defaults(domain):
 a=assessment(domain);c=rv.context(a)
 assert c['questions'][0]['question']==a['question']
 rv.validate(value(),c,candidate(),action='inspect_now',relevance='mechanism')

@pytest.mark.parametrize('mutation,fragment',[
 ({'question_id':'fake'},'unknown current question'),
 ({'context_refs':['invented']},'unknown or duplicate'),
 ({'claim_status':'verified'},'Metadata does not establish'),
 ({'comparison':'fully_covered'},'Fully covered'),
 ({'metadata_fields':['authors']},'Unknown metadata'),
 ({'expected_contributions':[]},'Potential reading gain'),
 ({'comparison':'method_known_other_contribution','expected_contributions':['method']},'Known method')])
def test_contradictory_or_unsupported_gain_is_rejected(mutation,fragment):
 with pytest.raises(ValueError,match=fragment):rv.validate(value(**mutation),rv.context(assessment()),candidate(),action='inspect_now',relevance='direct')

def test_duplicate_idea_is_not_an_inspection_candidate():
 v=value(verdict='no_additional_value',comparison='fully_covered',expected_contributions=[])
 with pytest.raises(ValueError,match='stop before acquisition'):rv.validate(v,rv.context(assessment()),candidate(),action='inspect_now',relevance='direct')
 rv.validate(v,rv.context(assessment()),candidate(),action='register_only',relevance='direct')

@pytest.mark.parametrize('contribution',['failure_explanation','applicability_condition','evaluation_method','counterevidence'])
def test_same_method_with_another_contribution_is_still_readable(contribution):
 v=value(comparison='method_known_other_contribution',expected_contributions=[contribution])
 rv.validate(v,rv.context(assessment()),candidate(),action='inspect_now',relevance='analogy')

def test_question_id_echoed_into_context_refs_is_tolerated():
 v=value(context_refs=['Q-current','B-current'])
 rv.validate(v,rv.context(assessment()),candidate(),action='inspect_now',relevance='direct')

def test_duplicate_non_question_ref_still_rejected():
 v=value(context_refs=['B-current','B-current'])
 with pytest.raises(ValueError,match='unknown or duplicate'):
  rv.validate(v,rv.context(assessment()),candidate(),action='inspect_now',relevance='direct')

@pytest.mark.parametrize('relevance',['mechanism','analogy'])
def test_not_relevant_rejection_allows_a_shared_topical_role(relevance):
 v=value(verdict='not_relevant',comparison='unknown',context_refs=[],expected_contributions=[])
 rv.validate(v,rv.context(assessment()),candidate(),action='reject',relevance=relevance)

def test_not_relevant_still_requires_rejection():
 v=value(verdict='not_relevant',comparison='unknown',context_refs=[],expected_contributions=[])
 with pytest.raises(ValueError,match='must be rejected'):
  rv.validate(v,rv.context(assessment()),candidate(),action='register_only',relevance='unrelated')

def test_known_method_with_other_contribution_can_still_be_no_additional_value():
 v=value(verdict='no_additional_value',comparison='method_known_other_contribution',expected_contributions=['method'],context_refs=['B-current'])
 rv.validate(v,rv.context(assessment()),candidate(),action='register_only',relevance='mechanism')

def test_fully_covered_non_paper_can_be_not_relevant():
 v=value(verdict='not_relevant',comparison='fully_covered',context_refs=['B-current'],expected_contributions=[])
 rv.validate(v,rv.context(assessment()),candidate(),action='reject',relevance='unrelated')

def test_missing_history_never_proves_novelty_or_duplication():
 a=assessment();a['reading_value_context']['history_coverage']='unknown';ctx=rv.context(a)
 with pytest.raises(ValueError,match='Unknown baseline/history'):rv.validate(value(),ctx,candidate(),action='inspect_now',relevance='direct')
 v=value(verdict='needs_brief_check',comparison='unknown',context_refs=[],expected_contributions=[])
 rv.validate(v,ctx,candidate(),action='inspect_now',relevance='direct')
 scope=rv.reading_scope(v)
 assert scope['mode']=='brief_check' and scope['max_initial_pages']==1 and scope['max_initial_text_chars']==6000
 assert not scope['automatic_deep_reading'] and not scope['adoption_eligible']

def test_title_only_can_receive_a_brief_check_but_not_gain_claim():
 c=candidate();c['abstract']=''
 with pytest.raises(ValueError,match='unavailable metadata'):rv.validate(value(),rv.context(assessment()),c,action='inspect_now',relevance='direct')
 v=value(verdict='needs_brief_check',comparison='unknown',metadata_fields=['title'],expected_contributions=[])
 rv.validate(v,rv.context(assessment()),c,action='inspect_now',relevance='direct')

def test_overclaiming_an_empty_field_alongside_a_real_one_is_tolerated():
 c=candidate();c['abstract']=''
 v=value(verdict='needs_brief_check',comparison='unknown',metadata_fields=['title','abstract'],expected_contributions=[])
 rv.validate(v,rv.context(assessment()),c,action='inspect_now',relevance='direct')

def test_overclaiming_an_empty_abstract_still_blocks_a_gain_claim():
 c=candidate();c['abstract']=''
 v=value(metadata_fields=['title','abstract'])
 with pytest.raises(ValueError,match='Potential reading gain'):rv.validate(v,rv.context(assessment()),c,action='inspect_now',relevance='direct')

def test_claiming_only_fields_that_are_all_empty_is_still_rejected():
 c=candidate();c['abstract']=''
 v=value(metadata_fields=['abstract'])
 with pytest.raises(ValueError,match='unavailable metadata'):rv.validate(v,rv.context(assessment()),c,action='inspect_now',relevance='direct')

def test_policy_ineligible_candidate_can_be_no_additional_value_with_unknown_comparison():
 c=candidate();c['version_type']='posted-content';c['landing_url']='https://ssrn.com/x'
 v=value(verdict='no_additional_value',comparison='unknown',expected_contributions=[])
 rv.validate(v,rv.context(assessment()),c,action='reject',relevance='direct')

def test_an_eligible_candidate_still_cannot_use_unknown_comparison_for_no_additional_value():
 c=candidate();c['version_type']='journal-article'
 v=value(verdict='no_additional_value',comparison='unknown',expected_contributions=[])
 with pytest.raises(ValueError,match='documented overlap'):rv.validate(v,rv.context(assessment()),c,action='reject',relevance='direct')

def test_missing_context_fails_before_any_model_or_discovery(tmp_path):
 from research_knowledge.store import Store
 a=assessment();a.pop('reading_value_context');store=Store(tmp_path/'empty')
 with pytest.raises(ValueError,match='context required'):sw.prepare(store,a,operation_id='offline',origin='user',intent='fixture')
 assert not store.all('usage') and not store.all('search_workflow')

def test_legacy_search_cannot_bypass_new_gate(tmp_path):
 s,w,m,p=setup(tmp_path);packet=s.get('search_query_packet',w['packet_id']);packet.pop('screening_policy_version');seal(s,'search_query_packet',packet)
 with pytest.raises(ValueError,match='Legacy search'):sw.generate_queries(s,w['id'],provider=p)
 assert m.calls==0

class Override:
 """Wrap the existing offline provider; change only the scholarly row."""
 def __init__(self,model,change):self.wrapped=model;self.change=change
 def __getattr__(self,name):return getattr(self.wrapped,name)
 def json_call(self,**kw):
  output,usage=self.wrapped.json_call(**kw)
  if kw['name']=='research_candidate_screening':
   for row in output['decisions']:
    if row['relevance']=='direct':self.change(row,output)
  return output,usage

def test_workflow_stops_duplicate_before_download_and_keeps_reason(tmp_path):
 s,w,m,p=ready(tmp_path)
 def change(row,out):
  row['reading_value']=value(verdict='no_additional_value',comparison='fully_covered',expected_contributions=[],delta='Entire proposed contribution duplicates known baseline')
  row['decision']='register_only';out['selected_ids']=[]
 p.provider=Override(m,change)
 w=sw.screen(s,w['id'],provider=p)
 assert w['status']=='screened' and w['selected_ids']==[]
 calls=[];w=sw.acquire_selected(s,w['id'],loader=lambda url:calls.append(url))
 assert calls==[] and w['pdf_attempts']==0
 task=s.get('task',w['screen_task_id'])
 assert any(x['reading_value']['verdict']=='no_additional_value' for x in task['output']['decisions'])

def test_contradictory_model_selection_is_quarantined(tmp_path):
 s,w,m,p=ready(tmp_path)
 def change(row,out):row['reading_value']=value(verdict='no_additional_value',comparison='fully_covered',expected_contributions=[])
 p.provider=Override(m,change);w=sw.screen(s,w['id'],provider=p)
 assert w['status']=='screening_failed' and not w.get('selected_ids') and s.all('provider_output')
 assert s.get('task',w['screen_task_id'])['failure_diagnostic']['reason_code']=='reading_value_duplicate_selected'
 with pytest.raises(ValueError):sw.acquire_selected(s,w['id'],loader=pdf)
 assert not s.all('oa_acquisition')

def test_brief_confirmation_handoff_is_not_adoption_or_automatic_deep_reading(tmp_path):
 s,w,m,p=ready(tmp_path)
 def change(row,out):row['reading_value']=value(verdict='needs_brief_check',comparison='unknown',expected_contributions=[],metadata_fields=['title'],delta='Abstract cannot establish whether missing conditions are covered')
 p.provider=Override(m,change);w=sw.screen(s,w['id'],provider=p);w=sw.acquire_selected(s,w['id'],loader=pdf)
 h=w['handoffs'][0]
 assert h['reading_scope']['mode']=='brief_check' and h['reading_scope']['max_initial_pages']==1
 assert not h['full_text_read'] and not h['adoption_eligible'] and not s.all('experiment_plan')


def test_legacy_direct_screen_requires_same_current_context(store):
 from test_discovery import request,fixture_transport,ScreenProvider
 from research_knowledge.discovery import discover,screen_candidates
 from research_knowledge.telemetry import usage_report
 req=request(store);d=discover(store,req['id'],query=req['question'],transport=fixture_transport)
 with pytest.raises(ValueError,match='context required'):
  screen_candidates(store,d['id'],request_id=req['id'],provider=ScreenProvider(),experiment_context={'experiment_id':'fixture'})
 assert usage_report(store,request_id=req['id'])['provider_calls']==0


def test_legacy_direct_screen_cannot_select_a_fully_covered_contribution(store):
 from test_discovery import request,fixture_transport,ScreenProvider,screening_context
 from research_knowledge.discovery import discover,screen_candidates
 req=request(store);d=discover(store,req['id'],query=req['question'],transport=fixture_transport)
 class Duplicate(ScreenProvider):
  def json_call(self,**kw):
   out,usage=super().json_call(**kw)
   out['decisions'][0]['reading_value']=value(verdict='no_additional_value',comparison='fully_covered',expected_contributions=[],metadata_fields=['title'])
   return out,usage
 task=screen_candidates(store,d['id'],request_id=req['id'],provider=Duplicate(),experiment_context=screening_context())
 assert task['status']=='failed' and task['failure_diagnostic']['reason_code']=='reading_value_duplicate_selected'
