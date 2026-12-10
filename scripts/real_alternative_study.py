"""Real, public-only alternative search; one 700-KRW operation; no training/integration."""
from pathlib import Path
import json
from research_knowledge.store import Store,dump
from research_knowledge import research_policy as policy
from research_knowledge.literature import register_literature
from research_knowledge.acquisition import fetch
from research_knowledge.approval import create_request
from research_knowledge.extraction import extract_pdf
from research_knowledge.passages import prepare_paper
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'output/real-alternative-study-20261101'
def main():
 if (OUT/'search.json').exists():raise ValueError('Search already performed; never rerun silently')
 store=Store(OUT/'store');question='학습 분포에서 검증 점수가 좋은 모델이 평가 환경의 입력 분포가 바뀌면 불리해질 수 있는가? 다른 분야에서 평가 설계에 가져올 아이디어와 적용 조건을 찾는다.'
 assessment={'project_id':'public-cross-domain-evaluation','question':question,'experiment_goal':'공개 가상 회귀 평가 시나리오에서 모델 비교의 타당성 검토',
 'knowledge_revision':'new-isolated-library-v1','experiment_revision':'public-hypothetical-scenario-v1','knowledge_status':'insufficient','state_confirmed':True,
 'local_comparison_can_answer':False,'why_external':'일반 검증과 분포 변화에 대한 이론적 적용 조건이 필요함. 실제 데이터의 효과 측정은 별도.',
 'context_type':'public_hypothetical_not_original_agent_state'}
 g=policy.check_need(store,assessment)
 queries=[{'query':'cross validation model selection distribution shift','role':'direct','reason':'검증 환경과 배포 환경 차이','transfer_conditions':'평가 분포와 예측 시점 정보 가용성 확인'},
 {'query':'Covariate Shift Adaptation by Importance Weighted Cross Validation Sugiyama','role':'mechanism','reason':'분야보다 입력 분포 차이와 평가 추정의 공통 메커니즘','transfer_conditions':'조건부 출력 분포 불변·밀도비·support 확인'},
 {'query':'causal inference transportability selection bias experimental comparison','role':'analogy','reason':'다른 모집단으로 결과를 옮기는 문제의 비유','transfer_conditions':'인과 식별과 예측 위험 추정을 같은 것으로 취급하지 않음'}]
 plan=policy.alternative_plan(store,g['id'],queries)
 plan=policy.approve_alternatives(store,plan['id'],'사용자: 실제 대체 탐색과 검토 문서 진행. 공개 자료만 처리, 요청당 700원 한도.')
 result=policy.run_alternatives(store,plan['id']);candidates=store.all('candidate')
 for c in candidates:register_literature(store,project_id=g['project_id'],source_kind='candidate',source_id=c['id'],reading_level='metadata_only',known_topics=[],possible_uses=['현재 질문과 연결되는지 선별 전 후보'],open_questions=['원문 미검토'])
 (OUT/'search.json').write_text(dump({'assessment':assessment,'plan':result,'candidates':candidates,'llm_calls':0,'mock_transport':False}),encoding='utf-8')
 print(dump({'real_search_queries':len(queries),'unique_candidates':len(candidates),'discoveries':[{'status':d['status'],'count':d.get('returned_candidates')} for d in store.all('discovery')]}),flush=True)
 # A publisher-hosted open version verified by its public JMLR record.
 url='https://jmlr.org/papers/volume8/sugiyama07a/sugiyama07a.pdf'
 req=create_request(store,origin='user',operation='search',question=url,reason='Read selected public mechanism paper',external=True,model='public-pdf',intent='사용자: 공개 대체 논문 탐색·필요 부분 읽기 진행')
 acquisition=fetch(store,url,req['id'])
 req=create_request(store,origin='user',operation='analyze',question=question,reason='Local source extraction only',paper_sha=acquisition['sha256'],external=False,intent='사용자: 선택 공개 논문 로컬 추출')
 paper=extract_pdf(store,store.root/acquisition['path'],req['id']);prepare_paper(store,paper['id'])
 register_literature(store,project_id=g['project_id'],source_kind='paper',source_id=paper['id'],reading_level='metadata_only',known_topics=['covariate shift','importance weighted cross validation'],possible_uses=['분포 변화에서 평가 설계 조건을 확인할 후보'],open_questions=['밀도비 추정·분산·현재 과제의 조건은 미확인'])
 (OUT/'source.json').write_text(dump({'paper_id':paper['id'],'acquisition':acquisition,'question':question,'project_id':g['project_id'],'title':'Covariate Shift Adaptation by Importance Weighted Cross Validation','authors':'Sugiyama, Krauledat, Mueller','year':2007,'scope':'Selected public paper; no private experiment data or original runtime'}),encoding='utf-8')
 print(dump({'downloaded_paper':paper['id'],'pages':paper['page_count'],'paid_calls':0}),flush=True)
if __name__=='__main__':main()
