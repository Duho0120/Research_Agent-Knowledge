from copy import deepcopy
from datetime import datetime,timezone
import pytest
from research_knowledge.paper_budget import PaperBudget,configure,settings,PolicyProvider
from research_knowledge import research_policy as rp
from research_knowledge import llm_wiki as lw
from research_knowledge.store import Store
from test_llm_wiki import packet,content,apply_content
from test_plan_memory import draft


def test_request_cap_includes_all_stages_and_persists_across_instances(store):
 b=PaperBudget('question-1',ledger=store);r=b.reserve('.20','analysis');b.settle(r,'.10')
 other=PaperBudget('question-1',ledger=Store(store.root));other.reserve('.20','embedding')
 assert other.report()['request_committed_krw']=='600.00'
 with pytest.raises(ValueError,match='request budget'):other.reserve('.06','review')


def test_daily_cap_shared_across_operations_and_kst_midnight(store):
 configure(store,per_request_krw=700,daily_krw=1000)
 before=lambda:datetime(2026,11,1,14,59,tzinfo=timezone.utc)
 after=lambda:datetime(2026,11,1,15,0,tzinfo=timezone.utc)
 a=PaperBudget('A',ledger=store,clock=before);a.reserve('.30','model')
 b=PaperBudget('B',ledger=store,clock=before)
 with pytest.raises(ValueError,match='Daily'):b.reserve('.30','model')
 c=PaperBudget('B',ledger=store,clock=after);c.reserve('.30','model')
 assert a.report()['day_kst']=='2026-11-01' and c.report()['day_kst']=='2026-11-02'
 # Same question does not receive another 700 KRW merely because the day changed.
 with pytest.raises(ValueError):PaperBudget('A',ledger=store,clock=after).reserve('.10','model')


def test_unknown_usage_blocks_other_operations_and_settings_are_changeable(store):
 b=PaperBudget('A',ledger=store);r=b.reserve('.1','model');b.settle(r,None)
 with pytest.raises(ValueError):PaperBudget('B',ledger=store).reserve('.01','embed')
 assert b.report()['unknown_calls']==1
 configure(store,per_request_krw=900,daily_krw=6000)
 assert settings(store)['per_request_krw']==900
 with pytest.raises(ValueError):configure(store,per_request_krw=0)


def test_over_budget_is_rejected_before_task_or_api_usage(store,seeded):
 from research_knowledge.approval import decide
 from test_llm_wiki import Fake
 p=packet(store,seeded);req=lw.request_update(store,p['id'],model='gpt-5.5');decide(store,req['id'],approve=True,note='Fake only')
 class Provider(Fake):model='gpt-5.5';max_output_tokens=4000
 provider=Provider(content(p));configure(store,per_request_krw=1)
 with pytest.raises(ValueError):lw.generate(store,p['id'],request_id=req['id'],provider=PolicyProvider(provider,PaperBudget('A',ledger=store)))
 assert provider.calls==0 and not store.all('usage') and not store.all('paper_spend')


def assessment(**changes):
 a={'project_id':'generic','question':'What method assumptions are missing?','experiment_goal':'Improve the supplied task',
 'knowledge_revision':'k1','experiment_revision':'e1','knowledge_status':'insufficient','state_confirmed':True,'local_comparison_can_answer':False,
 'why_external':'A method assumption remains unknown after checking existing records'}
 return dict(a,**changes)


@pytest.mark.parametrize('changes,route',[
 ({'state_confirmed':False},'needs_state_confirmation'),({'knowledge_status':'unknown'},'check_existing_knowledge_first'),
 ({'knowledge_status':'sufficient'},'reuse_existing_knowledge'),({'local_comparison_can_answer':True},'local_comparison_first'),
 ({'why_external':''},'external_need_not_justified'),({},'request_user_permission')])
def test_gate_is_event_driven_not_round_or_score_threshold(store,changes,route):
 g=rp.check_need(store,assessment(**changes));assert g['route']==route and not g['external_search_performed']
 assert not store.all('request')


def test_unchanged_pending_or_denied_need_is_not_requested_each_round(store):
 g=rp.check_need(store,assessment());r=rp.request_permission(store,g['id']);assert r['status']=='pending'
 again=rp.check_need(store,assessment());assert again['route']=='unchanged_need_already_requested'
 from research_knowledge.approval import decide
 decide(store,r['id'],approve=False,note='User declined')
 assert rp.check_need(store,assessment())['route']=='unchanged_need_already_requested'
 changed=rp.check_need(store,assessment(knowledge_revision='k2'));assert changed['route']=='request_user_permission'


def test_important_wiki_change_requires_fresh_approval_but_link_cleanup_is_auto(store,seeded):
 p=packet(store,seeded);apply_content(store,p)
 p=packet(store,seeded);o=content(p);o['claims'][0]['conditions']+=' Extra restriction.';o['claim_changes']=[{'id':'C-method','reason':'Narrow applicability'}]
 c=lw.propose(store,p['id'],content=o);result=rp.apply_wiki(store,c['id']);assert result['status']=='pending_user_review'
 with pytest.raises(ValueError):rp.apply_wiki(store,c['id'],'not-a-review')
 r=rp.decide_review(store,result['review']['id'],'approve','User reviewed source conditions')
 assert rp.apply_wiki(store,c['id'],r['id'])['status']=='applied'
 p=packet(store,seeded);o=deepcopy(p['base_content']);o['claim_changes']=[];o['title']='Clearer index title'
 c=lw.propose(store,p['id'],content=o);assert rp.apply_wiki(store,c['id'])['risk']['kind']=='routine_auto'


def test_hold_review_and_changed_source_cannot_apply(store,seeded):
 p=packet(store,seeded);c=lw.propose(store,p['id'],content=content(p));pending=rp.apply_wiki(store,c['id'])
 r=rp.decide_review(store,pending['review']['id'],'hold','Need source check')
 with pytest.raises(ValueError):rp.apply_wiki(store,c['id'],r['id'])
 assert not store.all('wiki_head')


def test_new_experiment_proposal_always_creates_user_notice_not_execution_permission(store,seeded):
 p,packet0,e=draft(store,seeded)
 notices=store.all('policy_review');assert len(notices)==1 and notices[0]['source_kind']=='experiment_plan'
 assert notices[0]['status']=='pending_user_review' and not notices[0]['execution_authority']
 assert 'previous' in notices[0]['comparison'] and 'unmeasured_effects' in notices[0]['comparison']
 assert not store.all('execution_approval')


def test_cross_domain_alternatives_are_bounded_and_need_explicit_scope_approval(store):
 g=rp.check_need(store,assessment())
 plan=rp.alternative_plan(store,g['id'],[
 {'query':'forecast validation','role':'direct','reason':'Current method','transfer_conditions':'Same information horizon'},
 {'query':'causal control design in another field','role':'analogy','reason':'Shared comparison problem','transfer_conditions':'Check assumptions before adopting'}])
 with pytest.raises(ValueError):rp.run_alternatives(store,plan['id'],transport=lambda u:pytest.fail('No permission'))
 p=rp.approve_alternatives(store,plan['id'],'User approved exact two metadata queries')
 result=rp.run_alternatives(store,p['id'],transport=lambda u:{'message':{'items':[]}})
 assert result['out_of_domain_allowed'] and result['status']=='completed' and len(result['discovery_ids'])==2
 with pytest.raises(ValueError):rp.run_alternatives(store,p['id'])
 assert all(not d['full_text_read'] for d in store.all('discovery'))


def test_atomic_budget_reservations_cannot_overrun_same_question(store):
 from concurrent.futures import ThreadPoolExecutor
 def reserve(_):
  try:PaperBudget('shared',ledger=store).reserve('.20','parallel');return True
  except ValueError:return False
 with ThreadPoolExecutor(max_workers=2) as pool:assert sum(pool.map(reserve,[1,2]))==1
 assert PaperBudget('shared',ledger=store).report()['request_committed_krw']=='400.00'


def test_missing_pdf_and_no_useful_alternatives_holds_without_inventing_knowledge(store):
 failed={'id':'OA-failed','status':'failed','error_type':'HTTPError'};store.put('oa_acquisition',failed)
 a=rp.unavailable_source(store,failed['id'])
 assert a['action']=='hold_and_request_user_input' and not a['new_knowledge_invented']
 g=rp.check_need(store,assessment());p=rp.alternative_plan(store,g['id'],[{'query':'other domain control comparison','role':'analogy','reason':'Shared mechanism','transfer_conditions':'Check applicability'}])
 assert rp.unavailable_source(store,failed['id'],p['id'])['action']=='pending_user_scope_review'
 p=rp.approve_alternatives(store,p['id'],'User scoped search')
 assert rp.unavailable_source(store,failed['id'],p['id'])['action']=='alternatives_ready_within_user_scope'
 rp.run_alternatives(store,p['id'],transport=lambda u:{'message':{'items':[]}})
 assert rp.unavailable_source(store,failed['id'],p['id'])['action']=='hold_and_request_user_input'


def test_historical_cost_import_counts_todays_spend_only_once(store):
 from research_knowledge.paper_budget import import_known_spend
 old={'id':'SP1','budget_id':'old','stage':'embedding','created_at':'2026-11-01T00:00:00+00:00','status':'settled','maximum_usd':'.1','actual_usd':'.05','usage':{'total_tokens':10}}
 assert import_known_spend(store,[old],'fixture')['imported_calls']==1
 assert import_known_spend(store,[old],'fixture')['imported_calls']==0
 b=PaperBudget('new',ledger=store,clock=lambda:datetime(2026,11,1,tzinfo=timezone.utc))
 assert b.report()['daily_committed_krw']=='100.00' and b.report()['request_committed_krw']=='0'


def test_user_review_document_distinguishes_input_snapshot_and_model_critique(store,seeded):
 from test_plan_memory import review
 p,packet0,e=draft(store,seeded);review(store,p)
 notice=store.all('policy_review')[0];text=rp.review_markdown(store,notice['id'])
 assert '기록 없음' in text and '현재 실행 앱 상태를 조회하지 않았습니다' in text
 assert '별도 모델 호출의 비판 검토' in text and '실험 실행 승인과 다릅니다' in text
 assert '기준 모델: None' not in text
