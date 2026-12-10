"""Public-only live verification; each stage once, shared 700-KRW operation."""
import argparse
from pathlib import Path
from research_knowledge.store import Store,dump
from research_knowledge import search_workflow as sw
from research_knowledge.paper_budget import PaperBudget,PolicyProvider
from research_knowledge.analysis import OpenAIProvider
from research_knowledge.local_app import load_local_app_settings
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'output/auto-search-flow-20261101'
OPERATION='auto-search-flow-20261101-01'

def main():
 parser=argparse.ArgumentParser();parser.add_argument('stage',choices=['queries','discover','screen','acquire','report']);args=parser.parse_args()
 OUT.mkdir(exist_ok=True,parents=True);store=Store(OUT/'store');budget=PaperBudget(OPERATION)
 if args.stage=='queries':
  if store.all('search_workflow'):raise ValueError('Live run already exists; no repeat calls')
  assessment={'project_id':'public-question-led-citation-evaluation','question':'검색 기반 답변에서 인용이 달렸지만 실제 주장을 뒷받침하지 못하는 문제를 평가하려면, 어떤 근거와 적용 조건을 우선 읽어야 하는가?',
   'experiment_goal':'공개 가상 RAG 평가 시나리오에서 인용 정확성 평가 아이디어 탐색',
   'knowledge_revision':'isolated-public-scenario-no-reusable-verified-knowledge-v1','experiment_revision':'public-hypothetical-no-runtime-state-v1',
   'knowledge_status':'insufficient','state_confirmed':True,'local_comparison_can_answer':False,
   'why_external':'인용 존재와 주장 지지의 차이를 평가하는 방법의 출처가 필요함. 실제 실험 결과나 비공개 정보 없음.',
   'context_type':'public_hypothetical_not_actual_experiment'}
  w=sw.prepare(store,assessment,operation_id=OPERATION,origin='user',intent='사용자: 남은 공개 검색 기능 구현과 실제 검증 진행. 건당 700원·일 5000원. 기존 에이전트 연결·학습 없음.')
 else:
  rows=store.all('search_workflow')
  if len(rows)!=1:raise ValueError('One isolated workflow required')
  w=rows[0]
 if args.stage in {'queries','screen'}:
  settings=load_local_app_settings(Path.home()/'ResearchAgent',credential_source='environment')
  if settings.model!='gpt-5.5':raise ValueError('Local high-cost model differs')
  provider=PolicyProvider(OpenAIProvider(settings.model,api_key=settings.api_key,max_output_tokens=2500 if args.stage=='queries' else 4000),budget,max_input_bytes=45000)
  w=(sw.generate_queries if args.stage=='queries' else sw.screen)(store,w['id'],provider=provider)
 elif args.stage=='discover':w=sw.discover_candidates(store,w['id'])
 elif args.stage=='acquire':w=sw.acquire_selected(store,w['id'])
 result={'stage':args.stage,'workflow':w,'budget':budget.report(),'actual_public_network':True,'mock_transport':False,
  'original_agent_connected':False,'experiment_executed':False}
 (OUT/(args.stage+'.json')).write_text(dump(result),encoding='utf-8')
 print(dump({'stage':args.stage,'status':w['status'],'workflow_id':w['id'],'candidate_count':len(w.get('candidate_ids',[])),
  'selected':w.get('selected_ids'),'handoffs':w.get('handoffs'),'request_krw':budget.report()['request_committed_krw'],'daily_krw':budget.report()['daily_committed_krw']}),flush=True)
 if args.stage=='report':
  calls=budget.report()['calls'];tokens=sum((c.get('usage') or {}).get('total_tokens') or 0 for c in calls)
  lines=['# 질문 기반 자동 검색 실제 검증','',f"- 종료 상태: {w['status']}",f'- 유료 호출: {len(calls)}회',f'- 집계된 토큰: {tokens}',
   f"- 이번 추정 비용: {budget.report()['request_committed_krw']}원",f"- 오늘 누적: {budget.report()['daily_committed_krw']}원",'- 환산은 예산용 1 USD = 2,000원 가정이며 실제 결제액이 아닙니다.','',
   '## 실제 생성한 검색어','']
  for q in w.get('queries',[]):lines += [f"- {q['role']}: {q['query']}",f"  - 연결 근거: {q['reason']}",f"  - 읽을 목적: {q['reading_goal']}"]
  lines+=['','## 외부 검색 결과','']
  for key in w.get('discovery_ids',[]):
   d=store.get('discovery',key);lines += [f"- {d['source']}: {d['status']}, {len(d['candidates'])}개, HTTP {d.get('http_status') or '기록 없음'}"]
  if w.get('screen_task_id'):
   t=store.get('task',w['screen_task_id']);lines+=['','## 후보 판단','']
   for d in t.get('output',{}).get('decisions',[]):
    c=store.get('candidate',d['candidate_id']);lines += [f"- {c['title']} — {d['material_type']} / {d['relevance']} / {d['decision']}",f"  - {d['reason']}",f"  - 필요한 부분: {d['reading_goal']}"]
  lines += ['','## 범위','', '- 공개 가상 질문으로 검증했습니다. Bike나 원래 앱 상태를 읽거나 변경하지 않았습니다.',
   '- PDF 로컬 추출은 LLM 본문 독해가 아닙니다. 현재 질문에 필요한 본문 선택·주장 검증은 기존 후속 모듈에 전달합니다.',
   '- 원문 미확보·무관 후보·예산 부족이면 부분 결과를 보존하고 멈춥니다. 자동 재시도나 주장 생성은 없습니다.']
  (OUT/'report.ko.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
if __name__=='__main__':main()
