"""One public-only paid idea/plan call, shared 700-KRW operation, no automatic apply."""
from pathlib import Path
import json
from research_knowledge.store import Store,dump,now
from research_knowledge.insights import prepare_insight
from research_knowledge import experiment_plans as ep
from research_knowledge.paper_budget import PaperBudget,PolicyProvider
from research_knowledge.analysis import OpenAIProvider
from research_knowledge.local_app import load_local_app_settings
from research_knowledge import research_policy as policy
from research_knowledge.literature import register_literature
OUT=Path(__file__).resolve().parents[1]/'output/real-alternative-study-20261101'
def main():
 if (OUT/'paid-started.json').exists():raise ValueError('Already attempted; no silent retry')
 store=Store(OUT/'store');source=json.loads((OUT/'source.json').read_text(encoding='utf-8'))
 ids=['B-fb79b2c33da7df9b','B-6140f0ced19e7725','B-06685f689739210e','B-6a56c258ed10e935','B-eecea9dd08181084','B-1b8237fb3ec2102f']
 es=[store.get('evidence',eid) for eid in ids];assert all(e['paper_id']==source['paper_id'] for e in es)
 ctx={'project_id':source['project_id'],'round_id':'public-cross-domain-proposal','experiment_id':'hypothetical-regression-evaluation',
 'question':source['question'],'objective':'가상의 회귀 모델 후보 비교에서 입력 분포가 바뀔 때 평가 설계의 적용 조건을 점검',
 'problem':'실제 성능 악화 관측이 아닌 공개 가상 사례. 기존 안은 학습 분포의 일반 CV로 후보를 비교하는 설계이며 평가 환경 일치와 정보 가용성은 미확인.',
 'baseline':{'id':'hypothetical-original-CV','verification':'public_scenario_not_real_runtime'},'active_axis':'model_selection_in_hypothetical_scenario',
 'user_insights':'not_supplied_no_assumption_of_empty','experiment_spec':{'metric':'MSE','metric_direction':'minimize','provenance':'metric chosen for this hypothetical regression scenario, not a universal policy'},
 'constraints':['공개 논문과 공개 가상 시나리오만 사용','원래 에이전트·데이터·실험·제출 변경 없음','단일 변경과 기존 유지·단순 대안·보류 비교',
 '원문은 PDF2·3·4·5의 선택 구절만 제공, 전편·실험·증명 검증 아님','학습 가중치와 검증 오차 가중치를 혼동하지 말 것',
 '시점에 따른 임의 가중치를 밀도비와 동일하게 취급하지 말 것','목표 분포 입력/라벨 접근 허용 여부와 조건부 출력 불변·support 조건은 미확인으로 보존']}
 bundle=prepare_insight(store,paper_id=source['paper_id'],context=ctx,evidence_ids=ids)
 observations=[{'id':'O-scenario','statement':'새 실측 관찰이나 점수가 없는 가상 사례: 기존 비교 계획은 일반 CV이며 배포 분포와의 일치를 확인하지 않았다는 시나리오를 검토한다.',
  'provenance':'public hypothetical scenario authored for isolated workflow validation','verification':'hypothetical_not_measured_not_original_agent_state'}]
 packet=ep.prepare_packet(store,bundle['id'],observations=observations,proposal_options=[])
 req=ep.request_plan(store,packet['id'],kind='experiment_plan_packet',model='gpt-5.5',origin='user',intent='사용자: 실제 대체 논문 탐색·아이디어 후보·사용자 검토 문서 진행. 공개 자료 외부 처리, 요청당 700원·하루5000원 이내.')
 budget=PaperBudget('public-alternative-study-20261101-01');settings=load_local_app_settings(Path.home()/'ResearchAgent',credential_source='environment')
 if settings.model!='gpt-5.5':raise ValueError('High-cost model policy changed')
 provider=PolicyProvider(OpenAIProvider(settings.model,api_key=settings.api_key,max_output_tokens=4000),budget)
 (OUT/'paid-started.json').write_text(dump({'at':now(),'packet_id':packet['id'],'request_id':req['id'],'operation_id':budget.key,'only_public_sources':True,'max_calls_this_script':1,'automatic_retry':False,'automatic_apply':False}),encoding='utf-8')
 try:
  result=ep.run_plan(store,packet['id'],request_id=req['id'],provider=provider)
  (OUT/'plan.json').write_text(dump(result),encoding='utf-8')
  print(dump({'status':result['status'],'plan_id':result['id'],'output':result.get('output')}),flush=True)
  if result['status']=='draft_for_independent_review':
   refs=list({(r['evidence_id'],r['quote']):r for r in result['output']['paper_assessment']['citations']+result['output']['experiment_plan']['paper_citations']}.values())
   register_literature(store,project_id=ctx['project_id'],source_kind='paper',source_id=source['paper_id'],reading_level='focused_read',
     known_topics=['covariate shift','importance weighted validation'],possible_uses=['분포 변화 가정과 평가 방법을 확인할 근거, 효과 입증 아님'],open_questions=['밀도비 추정·분산·실제 평가 조건의 적합성'],
     reading_note='선택된 가정·방법·한계 구절을 사용해 모델이 적용 판단과 검토 후보를 작성. 전편 읽기·실제 효과는 미검증.',evidence_refs=refs,bundle_id=bundle['id'],origin='recorded_model_consultation_not_human_source_approval')
   review=policy.review_request(store,'experiment_plan',result['id'])
   (OUT/'user-review.ko.md').write_text(policy.review_markdown(store,review['id']),encoding='utf-8')
 finally:(OUT/'budget.json').write_text(dump(budget.report()),encoding='utf-8')
if __name__=='__main__':main()
