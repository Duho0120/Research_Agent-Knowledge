"""Finalize isolated actual measurements as a report and local cross-round memory."""
from pathlib import Path
from decimal import Decimal
import json,sys
import numpy as np
from research_knowledge.store import Store,dump,digest,uid,now
from research_knowledge.round_memory import bind_knowledge,index_project,prepare_round_context
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'output/bike-local-performance-20261102'

def main():
 r=json.loads((OUT/'result.json').read_text(encoding='utf-8'));p=json.loads((OUT/'plan.json').read_text(encoding='utf-8'))
 if r['status']!='completed':raise ValueError('Do not finalize incomplete experiment')
 assert len(r['fold_results'])==5 and r['copy_hashes_unchanged'] and r['source_snapshot_hashes_unchanged']
 before=json.loads((OUT/'original-isolation-before.json').read_text(encoding='utf-8'));checks=[]
 for item in before['files']:
  path=Path(item['path']);after=digest(path.read_bytes()) if path.is_file() else None;checks.append({'path':str(path),'before_sha256':item['sha256'],'after_sha256':after,'unchanged':after==item['sha256']})
 (OUT/'isolation.json').write_text(dump({'original_files':checks,'all_checked_originals_unchanged':all(c['unchanged'] for c in checks),'original_state_writes':0,'submissions':0,'new_external_api_calls':0}),encoding='utf-8')
 variants=p['variants'];names={'trial032_linear':'기존 선형 가중치','previous_tail30':'이전 tail30','candidate_unweighted':'새 무가중치 후보'}
 old=json.loads((ROOT/'output/bike-critique-recheck-20261027/audit-result.json').read_text(encoding='utf-8'));oldfolds={x['name']:x for x in old['fold_results']}
 reproductions=[]
 for f in r['fold_results']:
  pred=np.genfromtxt(OUT/(f['name']+'-predictions.csv'),delimiter=',',names=True,dtype=None,encoding='utf-8')
  for v in variants:
   score=float(np.sqrt(np.mean((np.log1p(pred[v])-np.log1p(pred['actual_count']))**2)));assert abs(score-f['scores'][v]['rmsle'])<1e-12
  ref=oldfolds[f['name']]
  reproductions.append({'fold':f['name'],'linear_difference_from_previous_audit':f['scores']['trial032_linear']['rmsle']-ref['scores']['linear_ramp_0.6_1.4']['rmsle'],
   'tail_difference_from_previous_audit':f['scores']['previous_tail30']['rmsle']-ref['scores']['tail30_boost2']['rmsle']})
 (OUT/'measurement-validation.json').write_text(dump({'prediction_csv_recomputed_scores_pass':True,'previous_audit_reproduction':reproductions,'previous_audit_reproduced_within_1e_12':all(abs(v)<1e-12 for x in reproductions for k,v in x.items() if k!='fold'),'historical_saved_cv_difference':r['decision']['historical_reproduction_difference']}),encoding='utf-8')
 memory=Store(OUT/'knowledge');project='bike-isolated-performance-20261102'
 if memory.all('experiment_memory'):raise ValueError('Already archived; do not duplicate')
 hist=r['fold_results'][0]['scores'];metrics={v+'_historical_rmsle':hist[v]['rmsle'] for v in variants};metrics.update({v+'_proxy_mean_rmsle':r['decision']['proxy_means'][v] for v in variants})
 record={'id':uid('EM'),'created_at':now(),'project_id':project,'experiment_id':project,'status':'recorded',
  'observation':'Actual isolated local comparison of historical Bike weighting baselines and an unweighted control. Primary improvement='+str(r['decision']['primary_local_improvement'])+'; consistent improvement='+str(r['decision']['consistent_local_improvement']),
  'metrics':metrics,'conditions':{'plan_sha256':p['plan_sha256'],'data_sha256':p['input_manifest'][0]['sha256'],'seed':42,'folds':p['folds'],'model':p['model'],'limits':p['limits']},
  'verification':'computed_local_paired_measurements_not_hidden_test_or_causal_paper_effect',
  'source_provenance':{'result_path':str(OUT/'result.json'),'result_sha256':digest((OUT/'result.json').read_bytes()),'plan_source_id':p['plan_source_id'],'paper_role':p['paper_role']},'execution_authority':False}
 memory.put('experiment_memory',record);bind_knowledge(memory,project,'experiment_memory',record['id']);index_project(memory,project)
 context=prepare_round_context(memory,project_id=project,round_id='next-local-round',question='Bike unweighted baseline historical comparison',constraints=['No original agent integration or submission','Respect recorded data/split conditions'])
 (OUT/'next-round-context.json').write_text(dump(context),encoding='utf-8')
 lines=['# Bike 격리 로컬 성능 비교 결과','',
  '**새 후보는 무가중치 대조군입니다. 이전 논문 검토에서 직접 적용 가능한 기법이 없음을 확인한 뒤, 기존 관찰에 근거해 비판 검토한 비교 계획을 실행했습니다. 논문이 제안한 학습법을 그대로 적용한 실험이 아닙니다.**','',
  '| 평가 구간 | 기존 선형 | 이전 tail30 | 새 무가중치 | 새 후보 − 기존 선형 |','|---|---:|---:|---:|---:|']
 for f in r['fold_results']:
  scores=f['scores'];vals=[scores[v]['rmsle'] for v in variants];lines += [f"| {f['name']} | {vals[0]:.6f} | {vals[1]:.6f} | {vals[2]:.6f} | {vals[2]-vals[0]:+.6f} |"]
 means=r['decision']['proxy_means'];lines+=[f"| 월별 4구간 평균 | {means[variants[0]]:.6f} | {means[variants[1]]:.6f} | {means[variants[2]]:.6f} | {means[variants[2]]-means[variants[0]]:+.6f} |",'',
 'RMSLE는 낮을수록 좋습니다. 월별 평균은 동일 가중 평균이며 구간들이 독립적이라는 뜻은 아닙니다.','',
 '## 결과 확인 전에 고정한 판정','',f"- 주 비교 개선: {r['decision']['primary_local_improvement']}",
 f"- 월별까지 일관된 로컬 개선: {r['decision']['consistent_local_improvement']}",f"- 기존 선형 대비 월별 승리: {r['decision']['proxy_wins_vs_trial032']}/4",'',
 '## 같은 조건과 재현 검사','',
 '- 데이터 10,886행, 입력 특징 14개, log1p 타깃, HGB300회×Bagging15개, seed42를 고정했습니다.',
 '- 예측 CSV에서 RMSLE를 다시 계산해 저장된 점수와 일치하는지 확인했습니다.',
 f"- 직전 격리 감사의 기존 두 가중치 점수 재현: {all(abs(v)<1e-12 for x in reproductions for k,v in x.items() if k!='fold')}",
 f"- 더 오래된 trial032 저장 CV {p['historical_saved_cv']:.6f}와 이번 기준 재현 {hist['trial032_linear']['rmsle']:.6f}에는 차이가 있습니다. 원인을 단정하지 않습니다. 개선 비교는 이번에 같은 환경에서 다시 학습한 기준을 사용합니다.",
 '- casual/registered/count를 입력 특징으로 사용하지 않았으며 시간순 분할의 미래 행을 학습하지 않았습니다.',
 f"- 계산 시간: {r['seconds']:.2f}초. CPU 스레드2·동시학습1로 제한했습니다.",'',
 '## 범위와 비용','',
 '- 로컬 대회 데이터 사본의 결과입니다. Kaggle 제출 점수 0.3735와 직접 비교하지 않으며 새 제출·순위 변화는 측정하지 않았습니다.',
 '- 4개의 월별 proxy는 실제 월말 테스트 구간이 아니고 이전에 관찰한 기간입니다. 한 seed와 겹치는 학습 이력이므로 통계적 유의성·일반화를 주장하지 않습니다.',
 '- 개선 여부와 무관하게 논문 기능 자체의 인과적 효과를 입증하는 비교는 아닙니다.',
 '- 기존 프로젝트 쓰기·외부 API·새 LLM 호출·제출은 모두 없었습니다. 추가 논문 API 토큰·비용은 0입니다. 로컬 전력 비용은 측정하지 않았습니다.',
 f"- 검사한 기존 파일 모두 변경 없음: {all(c['unchanged'] for c in checks)}. 복사 데이터와 저장된 원본 스냅샷 해시도 유지됐습니다.",'',
 '## 다음 회차 재사용','',
 '- 측정 결과를 이 실험 전용 지식 저장소에 실제 로컬 관찰로 기록했습니다. 기존 에이전트나 활성 개선축은 변경하지 않았습니다.',
 f"- 다음 회차 RAG 검색 결과: {len(context['hits'])}건, 추가 모델 호출 {context['new_provider_calls']}회.",'',
 '[사전 계획](plan.ko.md) · [고정 계획 JSON](plan.json) · [측정 결과 JSON](result.json) · [점수 재계산·재현 검사](measurement-validation.json) · [격리 검사](isolation.json) · [다음 회차 기록](next-round-context.json)']
 (OUT/'report.ko.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
 print(dump({'report':str(OUT/'report.ko.md'),'decision':r['decision'],'historical_scores':{v:hist[v]['rmsle'] for v in variants},'originals_unchanged':all(c['unchanged'] for c in checks)}))
if __name__=='__main__':main()
