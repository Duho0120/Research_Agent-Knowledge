"""No real papers/calls: paper-only adoption and independent trial-value boundaries."""
from copy import deepcopy
import json
import pytest
from research_knowledge import source_policy as sp,experiment_plans as ep
from research_knowledge.insights import prepare_insight
from research_knowledge.cli import main
from research_knowledge.plan_memory import plan_view
from test_experiment_plans import setup,output,Fake,approved
from conftest import fixture_trial_value,qualify_fixture_source

@pytest.mark.parametrize('kind',sorted(sp.PAPER_TYPES))
def test_only_explicit_source_review_can_qualify_paper_types(store,seeded,kind):
 p,e,_=seeded;old=store.all('paper_source_assessment')[0]['output'];old['material_type']=kind
 if kind in {'preprint','working_paper'}:old['peer_review_status']='not_peer_reviewed'
 sp.record_assessment(store,p['id'],old,note='Explicit synthetic source review')
 gate=sp.eligibility(store,p['id']);assert gate['eligible'] and gate['material_type']==kind and not gate['execution_authority']

@pytest.mark.parametrize('kind',sorted(sp.EXCLUDED))
def test_nonpapers_never_adopt_even_with_doi_and_pdf(store,seeded,kind):
 p,e,_=seeded;o=deepcopy(store.all('paper_source_assessment')[0]['output']);o['material_type']=kind;o['identity_locator']='10.1234/not-proof'
 sp.record_assessment(store,p['id'],o,note='Synthetic excluded material')
 assert not sp.eligibility(store,p['id'])['eligible']
 b=prepare_insight(store,paper_id=p['id'],context={'project_id':'x','round_id':'r','experiment_id':'e','question':'A task question','objective':'Improve','problem':'A gap','constraints':[]},evidence_ids=[e['id']])
 packet=ep.prepare_packet(store,b['id'],observations=[{'id':'O1','statement':'Gap','provenance':'synthetic://gap','verification':'fixture'}],proposal_options=[])
 req=approved(store,packet['id'],'experiment_plan_packet');fake=Fake()
 with pytest.raises(ValueError,match='identity not eligible'):ep.run_plan(store,packet['id'],request_id=req['id'],provider=fake)
 assert not fake.calls and not store.all('usage')

def test_course_title_page_cannot_be_overridden_as_journal_article(store,seeded):
 p,e,_=seeded;e['text']='CS229: Machine Learning\nThis is a course project report.';store.put('evidence',e)
 qualify_fixture_source(store,p['id']) # A wrong explicit label must not override the document marker.
 assert sp.eligibility(store,p['id'])['reason']=='course_project_front_matter'

def test_paper_about_course_projects_is_not_a_course_report_rule(store,seeded):
 p,e,_=seeded;e['text']='Journal research article about how course projects affect learning.';store.put('evidence',e);qualify_fixture_source(store,p['id'])
 assert sp.eligibility(store,p['id'])['eligible']

def test_pdf_without_identity_review_stays_unknown(store,seeded):
 p,e,_=seeded
 with store.connect() as db:db.execute("DELETE FROM records WHERE kind='paper_source_assessment'")
 assert sp.eligibility(store,p['id'])['status']=='needs_source_check'

def test_changed_source_or_review_blocks_old_plan_before_call(store,seeded):
 p,e=setup(store,seeded);r=approved(store,p['id'],'experiment_plan_packet');fake=Fake()
 raw=store.all('paper_source_assessment')[0];raw['output']['venue']='silently changed';store.put('paper_source_assessment',raw)
 with pytest.raises(ValueError):ep.run_plan(store,p['id'],request_id=r['id'],provider=fake)
 assert not fake.calls

@pytest.mark.parametrize('field',['addresses_current_problem','adds_new_information','compares_baseline_and_simpler','addresses_prior_attempts','feasible_within_constraints','defines_success_and_stop'])
def test_applicability_cannot_override_failed_trial_value(store,seeded,field):
 p,e=setup(store,seeded);o=output(p,e)
 p['reading_gate']={'status':'ready_for_plan_review'};o['paper_assessment'].update(decision='conditional_transfer',missing_conditions=[])
 o['experiment_plan'].update(motivation='paper',paper_role='method_source');o['trial_value_assessment']['checks'][field]=False
 with pytest.raises(ValueError,match='Worth testing'):ep.validate_plan(o,p,{e['id']:e})

@pytest.mark.parametrize('decision',['not_worth_testing','needs_more_evidence'])
def test_unworthy_or_unknown_trial_cannot_propose_but_can_hold(store,seeded,decision):
 p,e=setup(store,seeded);o=output(p,e)
 p['reading_gate']={'status':'ready_for_plan_review'};o['paper_assessment'].update(decision='conditional_transfer',missing_conditions=[])
 o['experiment_plan'].update(motivation='paper',paper_role='method_source')
 v=o['trial_value_assessment'];v['decision']=decision;v['blocking_reasons']=['No new information from repeating previous comparison']
 with pytest.raises(ValueError,match='trial value'):ep.validate_plan(o,p,{e['id']:e})
 o['experiment_plan']['decision']='hold';ep.validate_plan(o,p,{e['id']:e})

def test_trial_value_must_cite_actual_history(store,seeded):
 p,e=setup(store,seeded);o=output(p,e);o['trial_value_assessment']['observation_uses'][0]['observation_id']='invented-run'
 with pytest.raises(ValueError,match='unknown experiment history'):ep.validate_plan(o,p,{e['id']:e})

def test_separate_value_record_and_independent_review(store,seeded):
 p,e=setup(store,seeded);r=approved(store,p['id'],'experiment_plan_packet');fake=Fake();plan=ep.run_plan(store,p['id'],request_id=r['id'],provider=fake)
 values=store.all('trial_value_assessment');assert len(values)==1 and values[0]['plan_id']==plan['id']
 assert not plan_view(store,plan['id'])['adoption_eligible'] # No independent review yet.
 rp=ep.review_packet(store,plan['id']);rr=approved(store,rp['id'],'experiment_plan_review_packet')
 result=ep.run_plan(store,rp['id'],request_id=rr['id'],provider=Fake(lambda o:o.update(trial_value_valid=False)))
 assert result['status']=='review_failed' and not plan_view(store,plan['id'])['adoption_eligible']

@pytest.mark.parametrize('domain,metric',[('forecasting','RMSLE'),('image segmentation','IoU'),('chemical synthesis','yield'),('retrieval','nDCG')])
def test_trial_value_checks_do_not_depend_on_bike_or_images(store,seeded,domain,metric):
 p,e=setup(store,seeded,metric);o=output(p,e);o['trial_value_assessment']['problem_connection']=domain+' current bottleneck'
 ep.validate_plan(o,p,{e['id']:e});assert o['experiment_plan']['metric']==metric

@pytest.mark.parametrize('version,expected',[('journal-article',True),('proceedings-article',True),('preprint',True),('course_project',False),('book-chapter',False),('other',False),('',False)])
def test_search_metadata_cannot_promote_arbitrary_pdf_or_doi(version,expected):
 c={'title':'Some relevant title','version_type':version,'doi':'10.1234/a','public_pdf_links':['https://example.invalid/a.pdf']}
 assert sp.candidate_gate(c)['eligible_for_inspection']==expected
 assert not sp.candidate_gate(c)['adoption_eligible']

def test_source_check_is_approved_tracked_and_quote_validated(store,seeded):
 p,e,_=seeded;packet=sp.prepare(store,p['id']);req=sp.request_check(store,packet['id'],model='test-model')
 class SourceModel:
  model='test-model';last_usage={};last_metadata={};calls=0
  def json_call(self,**kw):
   import json
   from conftest import fixture_wire_citations
   self.calls+=1
   return fixture_wire_citations(deepcopy(store.all('paper_source_assessment')[0]['output']),json.loads(kw['content'][0]['text'])),{'input_tokens':100,'output_tokens':100,'total_tokens':200}
 fake=SourceModel()
 with pytest.raises(PermissionError):sp.run_check(store,packet['id'],request_id=req['id'],provider=fake)
 assert fake.calls==0
 from research_knowledge.approval import decide
 decide(store,req['id'],approve=True,note='Synthetic user source check approval')
 r=sp.run_check(store,packet['id'],request_id=req['id'],provider=fake)
 assert r['origin']=='model_source_check' and sp.eligibility(store,p['id'])['eligible']
 assert len(store.all('usage'))==1

def test_legacy_cli_cannot_bypass_current_policy(tmp_path,capsys):
 assert main(['--data',str(tmp_path),'grounded-approve','old-plan','--state','missing.json','--intent','old approval'])==2
 assert 'Legacy planning CLI' in capsys.readouterr().err

def test_model_cannot_select_course_report_as_preprint(tmp_path):
 from test_search_workflow import setup as search_setup,crossref,FEED
 from research_knowledge import search_workflow as sw
 s,w,m,p=search_setup(tmp_path);w=sw.generate_queries(s,w['id'],provider=p)
 feed=FEED.replace(b'Retrieval evaluation',b'Course project report on retrieval evaluation')
 w=sw.discover_candidates(s,w['id'],crossref_transport=crossref,arxiv_transport=lambda _:feed)
 w=sw.screen(s,w['id'],provider=p)
 assert w['status']=='screening_failed' and not w.get('selected_ids')

def test_unworthy_result_survives_as_caution_in_next_round(store,seeded):
 p,e=setup(store,seeded)
 def hold(o):
  o['experiment_plan']['decision']='hold';o['trial_value_assessment']=fixture_trial_value(e,worth=False)
 r=approved(store,p['id'],'experiment_plan_packet');draft=ep.run_plan(store,p['id'],request_id=r['id'],provider=Fake(hold))
 assert draft['status']=='draft_for_independent_review'
 from research_knowledge.round_memory import search_memory
 hits=search_memory(store,'arbitrary-project','information_gain')
 assert any('not_worth_testing' in h['text'] and h['role']=='caution' for h in hits)
 assert not plan_view(store,draft['id'])['adoption_eligible']

def test_nonpaper_cannot_be_promoted_to_new_wiki_paper_knowledge(store,seeded):
 from research_knowledge import llm_wiki as lw
 p,e,_=seeded;o=deepcopy(store.all('paper_source_assessment')[0]['output']);o['material_type']='course_project'
 sp.record_assessment(store,p['id'],o,note='Synthetic coursework exclusion')
 with pytest.raises(ValueError,match='identity-checked paper evidence'):lw.prepare(store,project_id='topic-project',topic='method',question='A question',sources=[{'kind':'evidence','id':e['id']}])
 assert not store.all('wiki_packet')

def test_wiki_packet_requires_source_identity_to_remain_current(store,seeded):
 from research_knowledge import llm_wiki as lw
 p,e,_=seeded;packet=lw.prepare(store,project_id='topic-project',topic='method',question='A question',sources=[{'kind':'evidence','id':e['id']}])
 o=deepcopy(store.all('paper_source_assessment')[0]['output']);o['material_type']='unknown';sp.record_assessment(store,p['id'],o,note='Source identity uncertain')
 with pytest.raises(ValueError,match='Wiki paper identity changed'):lw.check_packet(store,packet['id'])

def test_paper_metadata_with_coursework_pdf_cannot_handoff_for_reading(tmp_path):
 from test_search_workflow import ready
 from research_knowledge import search_workflow as sw
 import pymupdf
 s,w,m,p=ready(tmp_path);w=sw.screen(s,w['id'],provider=p)
 def course_pdf(_):
  doc=pymupdf.open();page=doc.new_page();page.insert_text((72,72),'CS229: Machine Learning\nCourse project report on evaluation reliability. '*3)
  raw=doc.tobytes();doc.close();return raw
 w=sw.acquire_selected(s,w['id'],loader=course_pdf)
 assert w['status']=='hold_no_usable_full_text' and not w['handoffs']
 assert any(x['reason']=='full_text_is_nonpaper' for x in w['unavailable'])
