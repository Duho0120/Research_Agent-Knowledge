"""Offline cross-round demonstration using preserved actual records; no new training."""
from pathlib import Path
import json,collections
from research_knowledge.store import Store,dump,digest,now
from research_knowledge.round_memory import bind_knowledge,index_project,prepare_round_context,round_context_markdown,validate_round_context
from research_knowledge.wiki import export_wiki
root=Path(__file__).resolve().parents[1];store=Store(root/'data/bike-completion-20261027')
out=root/'output/bike-round-memory-20261027';out.mkdir(parents=True,exist_ok=True)
case_path=root/'output/bike-case/case.json';case=json.loads(case_path.read_text(encoding='utf-8'))
for trial in case['trials']:
    record={'id':'XM-bike-'+trial['trial_id'],'experiment_id':trial['trial_id'],'status':'recorded','created_at':now(),
        'observation':'Historical Bike Sharing temporal weighting comparison. Local validation rank and submitted RMSLE rank differed between trial_032 and trial_033. This snapshot does not establish the cause.',
        'metrics':{'local_rmsle':trial['local_rmsle'],'submitted_rmsle':trial['submitted_rmsle'],'rank':trial['rank']},
        'conditions':{'validation':trial['validation'],'weighting':trial['weighting'],
                      'comparison_condition_id':'historical-trial032-033-fixed-split','new_training':False,
                      'note':'Historical snapshot; not the new five-fold isolated audit, and not a live original runtime state.'},
        'verification':'copied_historical_records_not_new_measurement_or_independent_reproduction',
        'source_provenance':{'file':str(case_path),'sha256':digest(case_path.read_bytes()),'json_path':'trials/'+trial['trial_id']}}
    store.put('experiment_memory',record);bind_knowledge(store,'bike-sharing-demand','experiment_memory',record['id'])
a=json.loads((root/'output/bike-completion-20261027/effective-analysis.json').read_text(encoding='utf-8'))
bind_knowledge(store,'bike-sharing-demand','analysis',a['id'])
for disposition in store.all('review_disposition'):
    if disposition['analysis_id']==a['id']:bind_knowledge(store,'bike-sharing-demand','review_disposition',disposition['id'])
for audit in store.all('audit_result'):
    if audit.get('status')=='completed' and audit.get('experiment_id')=='bike-completion-20261027':
        bind_knowledge(store,'bike-sharing-demand','audit_result',audit['id'])
info=index_project(store,'bike-sharing-demand')
constraints=['격리된 다음 회차의 준비 예시이며 원래 실행 중인 회차 번호나 상태를 변경하지 않는다.',
             '기존 에이전트 연결·코드/상태 변경·제출 없음.',
             '논문 주장은 의미/사람 검토 대기이며 비판 검토가 보류된 상태다.',
             '과거 80/20 점수와 새 월별 proxy 점수를 동일 조건의 기록처럼 비교하지 않는다.',
             '새 논문 검색이나 유료 분석은 이 참고 자료 생성으로 승인되지 않는다.',
             '사용자 인사이트와 원래 런타임 상태는 이 자료에서 새로 확인하지 않았다.']
pack=prepare_round_context(store,project_id='bike-sharing-demand',round_id='isolated-next-round-preview',
    question='다음 회차 temporal weighting 가중치 validation 검증 순위 rank RMSLE 보류 hold 사유는 무엇인가?',constraints=constraints)
(out/'next-round-context.json').write_text(dump(pack),encoding='utf-8')
(out/'next-round-context.ko.md').write_text(round_context_markdown(pack),encoding='utf-8')
from copy import deepcopy
from research_knowledge.planning import propose_plan
historical=json.loads((root/'output/bike-live-20261027/plan-hold.json').read_text(encoding='utf-8'))
snapshot=deepcopy(historical['state_snapshot'])
snapshot.update(project_id='bike-sharing-demand',round_id=pack['round_id'],snapshot_use='historical_copy_for_isolated_next_round_preparation_not_current_runtime')
assessment=deepcopy(historical['assessment'])
assessment.update(decision='hold',axis_action='audit',target_axis='validation_representativeness',
    rationale='검색된 trial_032/033 기록에서 local/submitted RMSLE 후보 우열이 달랐다. 논문은 자기회귀 조건을 다루며 현재 외생 특징 HGB에 일반 K-fold를 바로 적용할 근거가 아니다. 이전 비판 검토가 거절돼 실제 학습은 보류한다.',
    conditions='기존 코드/상태/개선 축과 시도 이력을 유지한다. 논문 의미 검토와 일관된 비판 검토가 먼저이며, 승인된 경우에만 사전 정의한 사본 감사로 진행한다. days16-19는 월말의 대리 구간이다.',
    single_change='실행 없이 다음 회차의 검증 대표성 감사 제안만 준비한다.',
    comparison_condition_id='bike-fixed-weighting-chronological-proxy-v1')
plan=propose_plan(store,a['hypotheses'][0],state_snapshot=snapshot,assessment=assessment,round_context_id=pack['id'])
(out/'next-round-plan-hold.json').write_text(dump(plan),encoding='utf-8')
summary={'created_at':now(),'index':info,'context_id':pack['id'],'retrieved_roles':dict(collections.Counter(c['role'] for c in pack['hits'])),
    'retrieved_source_ids':[c['source_id'] for c in pack['hits']],'prior_trial_ids':[c['source_round'] for c in pack['hits'] if c['source_kind']=='experiment_memory'],
    'caution_cards':len(pack['project_cautions']),'source_check':validate_round_context(store,pack['id']),
    'prepared_plan_id':plan['id'],'prepared_plan_status':plan['status'],'plan_uses_round_context':plan['round_context_id'],
    'new_api_calls':0,'new_training_runs':0,'original_integration':False,
    'generation':'Retrieval context only; no LLM used to generate or execute a next plan.'}
(out/'demo-result.json').write_text(dump(summary),encoding='utf-8')
export_wiki(store,root/'vault-bike-completion-20261027')
print(dump(summary))
