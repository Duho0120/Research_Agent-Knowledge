"""Offline runtime policy acceptance; no new paid calls, no original-agent state."""
from pathlib import Path
from copy import deepcopy
import sqlite3,shutil,json,re
from research_knowledge.store import Store,dump,digest
from research_knowledge import llm_wiki as lw
from research_knowledge import research_policy as rp
from research_knowledge.paper_budget import PaperBudget
from research_knowledge.wiki import export_wiki
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'output/research-policy-20261101/demo'
def main():
 if (OUT/'result.json').exists():raise ValueError('Use a fresh demo directory; do not overwrite policy history')
 old=ROOT/'output/six-stages-20261101/store';before=digest((old/'knowledge.sqlite3').read_bytes());store=Store(OUT/'store')
 with sqlite3.connect((old/'knowledge.sqlite3').as_uri()+'?mode=ro',uri=True) as src,sqlite3.connect(store.db_path) as dst:src.backup(dst)
 for relative in {p['original'] for p in store.all('paper')}|{e['asset'] for e in store.all('evidence') if e.get('asset')}:
  src=(old/relative).resolve();dst=(store.root/relative).resolve()
  if not src.is_relative_to(old) or not dst.is_relative_to(store.root):raise ValueError('Unsafe asset')
  if src.is_file():dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst)
 h=next(h for h in store.all('wiki_head') if h['project_id']=='bike-observation-and-paper-plan');r,p=lw.check_revision(store,h['revision_id'])
 prepared=lw.prepare(store,project_id=h['project_id'],topic=h['topic'],question='Metadata-only title cleanup',sources=p['source_refs'],related_pages=p['related_page_ids'])
 routine=deepcopy(r['content']);routine['title']='교차검증의 적용 조건과 전제';routine['claim_changes']=[]
 c=lw.propose(store,prepared['id'],content=routine);auto=rp.apply_wiki(store,c['id']);assert auto['risk']['kind']=='routine_auto'
 prepared=lw.prepare(store,project_id=h['project_id'],topic=h['topic'],question='정책 검사 시연: 적용 조건 변경은 사용자 검토 전 반영하지 않음',sources=p['source_refs'],related_pages=p['related_page_ids'])
 changed=deepcopy(routine);changed['claims'][0]['conditions']+=' 정책 검사 시연에서 추가한 미확인 조건: 실제 적용은 별도 검토.'
 changed['claim_changes']=[{'id':changed['claims'][0]['id'],'reason':'정책 검사 전용 caller-authored 변경안, 새 논문 결론 아님'}]
 c=lw.propose(store,prepared['id'],content=changed);pending=rp.apply_wiki(store,c['id']);assert pending['status']=='pending_user_review'
 before_head=lw.head(store,h['id']);rp.decide_review(store,pending['review']['id'],'hold','격리 시연: 검토 전 조건 변경은 보류')
 try:rp.apply_wiki(store,c['id'],pending['review']['id']);raise AssertionError('Held change applied')
 except ValueError:pass
 assert lw.head(store,h['id'])==before_head
 plan=store.all('experiment_plan')[0];notice=rp.review_request(store,'experiment_plan',plan['id'])
 (OUT/'experiment-review.ko.md').write_text(rp.review_markdown(store,notice['id']),encoding='utf-8')
 (OUT/'wiki-review.ko.md').write_text(rp.review_markdown(store,pending['review']['id']),encoding='utf-8')
 a={'project_id':h['project_id'],'question':'평가 구간이 바뀔 때 비교 후보 판단에 필요한 조건은 무엇인가?','experiment_goal':'현재 질문의 방법 조건 확인',
 'knowledge_revision':'demo-knowledge-v1','experiment_revision':'historical-snapshot-v1','knowledge_status':'insufficient','state_confirmed':True,'local_comparison_can_answer':False,
 'why_external':'구조화된 시연 입력: 기존 지식에서 필요한 방법 조건이 부족하다고 가정'}
 cases=[]
 for changes in ({'knowledge_status':'sufficient'},{'state_confirmed':False},{'local_comparison_can_answer':True},{}):cases.append(rp.check_need(store,dict(a,**changes)))
 g=cases[-1];permission=rp.request_permission(store,g['id']);assert permission['status']=='pending'
 repeated=rp.check_need(store,a);assert repeated['route']=='unchanged_need_already_requested'
 alternatives=rp.alternative_plan(store,g['id'],[
 {'query':'forecast validation assumptions','role':'direct','reason':'직접 문제','transfer_conditions':'예측 시점·검증 조건 확인'},
 {'query':'domain adaptation distribution shift comparison','role':'mechanism','reason':'분야보다 분포 차이라는 공통 문제를 탐색','transfer_conditions':'관측 정보·가정·평가 조건 대조'},
 {'query':'causal control comparison methodology','role':'analogy','reason':'다른 분야의 대조 설계 아이디어','transfer_conditions':'인과 효과를 입증한 것으로 가져오지 않음'}])
 # Metadata execution is mocked and clearly separate from the pending real research permission.
 approved=rp.approve_alternatives(store,alternatives['id'],'격리 모의 응답 테스트용: 지정 3개 검색어만 승인, 실제 네트워크 없음')
 results=rp.run_alternatives(store,approved['id'],transport=lambda url:{'message':{'items':[]}})
 store.put('oa_acquisition',{'id':'OA-policy-fixture','status':'failed','error_type':'FixtureOnlyNotNetwork'})
 recovery=rp.unavailable_source(store,'OA-policy-fixture',results['id']);assert recovery['action']=='hold_and_request_user_input'
 # Cost simulations use a separate ledger; these amounts are not actual API costs.
 simulated=Store(OUT/'simulation-only-ledger');budget=PaperBudget('simulated-question',ledger=simulated)
 reserved=budget.reserve('.20','fixture');budget.settle(reserved,'.10')
 try:budget.reserve('.26','fixture');raise AssertionError('Request cap not enforced')
 except ValueError:pass
 export_wiki(store,OUT/'vault')
 broken=[]
 for f in (OUT/'vault').rglob('*.md'):
  for target in re.findall(r'\[\[([^\]]+)\]\]',f.read_text(encoding='utf-8')):
   if not (OUT/'vault'/(target+'.md')).exists():broken.append(target)
 assert not broken and digest((old/'knowledge.sqlite3').read_bytes())==before
 report={'routine_auto_applied':True,'important_change_held_and_not_applied':True,'experiment_review_id':notice['id'],'wiki_review_id':pending['review']['id'],
 'gate_routes':[g['route'] for g in cases]+[repeated['route']],'actual_permission_status':permission['status'],'cross_domain_queries':results['queries'],
 'alternative_execution':'mock_transport_no_network','missing_source_recovery':recovery['action'],'request_budget_simulation_blocked':True,
 'simulated_costs_not_actual_API':True,'source_database_unchanged':True,'broken_wiki_links':broken,'new_paid_calls':0,'new_API_tokens':0,'new_API_cost_usd':'0','original_agent_integration':False}
 (OUT/'result.json').write_text(dump(report),encoding='utf-8');print(dump(report),flush=True)
if __name__=='__main__':main()
