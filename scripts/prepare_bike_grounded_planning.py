"""Prepare a real Bike next-plan input and PENDING scope; no model or training calls."""
from pathlib import Path
from copy import deepcopy
import json
from research_knowledge.store import Store,dump,now
from research_knowledge.round_memory import prepare_round_context,round_context_markdown
from research_knowledge.autoplanning import request_planning,already_completed
from research_knowledge.wiki import export_wiki
root=Path(__file__).resolve().parents[1];out=root/'output/bike-autoplanning-20261027'
if (out/'input-preview.json').exists():raise SystemExit('Preview exists; inspect it rather than duplicate pending requests')
out.mkdir(parents=True,exist_ok=True);s=Store(root/'data/bike-completion-20261027')
review=json.loads((root/'output/bike-critique-recheck-20261027/critique.json').read_text(encoding='utf-8'))
analysis=s.get('analysis',review['analysis_id'])
old=json.loads((root/'output/bike-live-20261027/plan-hold.json').read_text(encoding='utf-8'))
state=deepcopy(old['state_snapshot']);state.update(project_id='bike-sharing-demand',round_id='grounded-next-round-preview',
    snapshot_use='historical_copy_for_isolated_planning_not_current_original_runtime')
constraints=['원래 에이전트 연결·코드/상태 쓰기·제출 없음.',
    '현재 상태는 과거 사본이며 원래 런타임과 사용자 인사이트를 새로 확인하지 않았다. 모르는 상태를 비어 있음으로 간주하지 않는다.',
    '이미 완료한 5분할 비교를 중복 실행하지 않는다. 새 실험을 억지로 선택하지 않는다.',
    '논문 주장·실험 적용 해석·실제 관찰을 구분한다. C-14의 인용 보완과 사람 원문 검토는 대기다.',
    '계획 생성과 비판 검토는 실행 승인이 아니다. 추가 조사는 사용자 승인 대기 요청으로만 남긴다.']
question='완료된 Bike 가중치 격리 비교와 논문 조건을 바탕으로 다음 회차의 개선 축을 유지·보완·전환·보류 중 어떻게 판단해야 하는가?'
pack=prepare_round_context(s,project_id='bike-sharing-demand',round_id=state['round_id'],question=question,constraints=constraints)
prior=json.loads((root/'output/bike-completion-20261027/protocol.json').read_text(encoding='utf-8'))
followup=deepcopy(prior);followup.update(experiment_id=state['round_id'],user_authorization='PROPOSED ONLY: execution requires a later explicit user approval',comparison_condition_id='bike-fixed-weighting-new-month-proxy-v2')
followup['folds']=[{'name':'proxy_'+month,'type':'monthly_proxy','month':month,'training_cutoff_day':15,'validation_days':[16,17,18,19]} for month in ('2012-02','2012-05','2012-08','2012-11')]
options={'completed_reference_audit':prior,'proposed_other_months':followup}
req=request_planning(s,context_id=pack['id'],analysis_id=analysis['id'],origin='agent',model='gpt-5.5')
for name,value in [('state.json',state),('round-context.json',pack),('protocol-options.json',options),('pending-request.json',req)]:
    (out/name).write_text(dump(value),encoding='utf-8')
(out/'round-context.ko.md').write_text(round_context_markdown(pack),encoding='utf-8')
preview={'prepared_at':now(),'analysis_id':analysis['id'],'context_id':pack['id'],'pending_request_id':req['id'],
    'pending_request_status':req['status'],'max_new_calls_after_user_approval':2,'max_images':0,
    'retrieved_roles':[c['role'] for c in pack['hits']],
    'completed_protocol_options':[key for key,spec in options.items() if already_completed(s,spec)],
    'state_scope':state['snapshot_use'],'new_paid_calls':0,'new_training_runs':0,'original_integration':False,
    'expected_behavior':'Unknown insights and completed comparisons must not be silently converted to an execution candidate. Hold/revise/reject is valid.',
    'execution_scope':'Generation/review only. Proposed other-month comparison is not authorized for execution.'}
(out/'input-preview.json').write_text(dump(preview),encoding='utf-8')
export_wiki(s,root/'vault-bike-completion-20261027')
print(dump(preview))
