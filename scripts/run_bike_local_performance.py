"""One preregistered isolated Bike comparison. Local fits only; no API or submission."""
from pathlib import Path
from time import perf_counter
from copy import deepcopy
import argparse,json,shutil,importlib.util,platform
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import BaggingRegressor,HistGradientBoostingRegressor
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits
from research_knowledge.store import dump,digest,now
from research_knowledge.experiment import MODEL_CONFIG,split_fold,temporal_weights
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'output/bike-local-performance-20261102'
VARIANTS=('trial032_linear','previous_tail30','candidate_unweighted')

def feature_matrix(df):
 spec=importlib.util.spec_from_file_location('isolated_bike_features',OUT/'inputs/features.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
 x=module.build_feature_matrix(df,datetime_col='datetime');hr=x['dt_hour'].to_numpy(dtype=float);mon=x['dt_month'].to_numpy(dtype=float)
 return x.assign(hr_sin=np.sin(2*np.pi*hr/24.0),hr_cos=np.cos(2*np.pi*hr/24.0),mon_sin=np.sin(2*np.pi*mon/12.0),mon_cos=np.cos(2*np.pi*mon/12.0)).drop(columns=['dt_hour','dt_month'])

def prepare():
 if (OUT/'plan.json').exists():raise ValueError('Plan already frozen; inspect rather than overwrite')
 (OUT/'inputs').mkdir(parents=True,exist_ok=True)
 files={'train.csv':ROOT/'data/bike-audit-inputs-20261027/train.csv','features.py':ROOT/'data/bike-audit-inputs-20261027/features.py',
  'trial032_train_step.py':ROOT/'output/bike-case/snapshot/experiments/bike-sharing-demand/trial_032/internal/code_snapshot/train_step.py'}
 manifest=[]
 for name,source in files.items():
  raw=source.read_bytes();dest=OUT/'inputs'/name;dest.write_bytes(raw);manifest.append({'source':str(source),'copy':str(dest),'sha256':digest(raw)})
 proposal=json.loads((ROOT/'output/bike-experiment-plan-20261031/generated-plan.json').read_text(encoding='utf-8'))
 critique=json.loads((ROOT/'output/bike-experiment-plan-20261031/independent-review.json').read_text(encoding='utf-8'))
 assert proposal['output']['experiment_plan']['motivation']=='observations' and critique['output']['verdict']=='keep' and critique['plan_id']==proposal['id']
 df=pd.read_csv(OUT/'inputs/train.csv');df['datetime']=pd.to_datetime(df.datetime);df=df.sort_values('datetime').reset_index(drop=True)
 x=feature_matrix(df);metrics=json.loads((ROOT/'output/bike-case/snapshot/experiments/bike-sharing-demand/trial_032/metrics.json').read_text(encoding='utf-8'))
 assert list(x.columns)==metrics['feature_columns'] and 'casual' not in x and 'registered' not in x and 'count' not in x
 folds=[{'name':'historical_80_20','type':'chronological_fraction','fraction':0.8}]+[{'name':'proxy_'+m,'type':'monthly_proxy','month':m,'training_cutoff_day':15,'validation_days':[16,17,18,19]} for m in ['2012-03','2012-06','2012-09','2012-12']]
 split_info=[]
 for f in folds:
  tr,va=split_fold(df,f);split_info.append({'name':f['name'],'train_index_sha256':digest(tr.tobytes()),'valid_index_sha256':digest(va.tobytes()),'n_train':len(tr),'n_valid':len(va)})
 plan={'created_at':now(),'user_authorization':'일단 이대로 딱 로컬에서만 실험 계획 세워서 돌려보자 로컬에서 이전 보다 성능을 올리는 데 성공했는지 보고싶어',
  'purpose':'Local historical Bike controlled comparison, not modifying current running agent','input_manifest':manifest,'rows':len(df),'feature_columns':list(x.columns),
  'model':{'estimator':MODEL_CONFIG,'bagging':{'n_estimators':15,'max_samples':0.75,'bootstrap':True,'n_jobs':1,'random_state':42},'target':'log1p(count)','prediction':'expm1 then clip_min0'},
  'variants':list(VARIANTS),'primary_change':'Only training sample weights: add unweighted control','folds':folds,'split_manifest':split_info,
  'decision_rules':{'primary_local_improvement':'Unweighted historical_80_20 RMSLE strictly lower than BOTH reproduced weighted baselines',
   'consistent_local_improvement':'Primary improvement plus unweighted mean monthly-proxy RMSLE lower than BOTH baselines and wins vs trial032 in at least 3 of 4 proxies',
   'no_tuning':'No candidate or threshold changes after viewing results'},
  'paper_role':'Applicability guard only. Reviewed paper does not propose unweighted training. Latest VERICITE medical QA paper is not a Bike method source.',
  'plan_source_id':proposal['id'],'plan_source_sha256':digest((ROOT/'output/bike-experiment-plan-20261031/generated-plan.json').read_bytes()),
  'critique_sha256':digest((ROOT/'output/bike-experiment-plan-20261031/independent-review.json').read_bytes()),
  'historical_saved_cv':metrics['value'],'historical_lb_reference_not_comparable':0.3735,
  'resources':{'native_threads':2,'bagging_jobs':1,'fits':15},'new_llm_calls':0,'submissions':0,
  'limits':['Same previously inspected validation periods, not fresh unseen confirmation.','Monthly days16-19 are labeled proxies, not Kaggle hidden days20-end.',
   'One random seed; overlapping history folds are not independent.','Archived code/data/runtime may not reproduce historical saved score exactly; report discrepancy.',
   'Local score changes do not prove leaderboard improvement or causal value of the paper feature.']}
 plan['plan_sha256']=digest(dump(plan).encode());(OUT/'plan.json').write_text(dump(plan),encoding='utf-8')
 lines=['# 로컬 Bike 격리 비교 계획','', '- 기존 학습/실험 상태와 제출은 변경하지 않습니다. 저장된 데이터 사본을 새 폴더에 복사했습니다.',
  '- 이전 검토를 통과한 무가중치 대조군 계획을 사용합니다. 논문이 제안한 기법으로 표현하지 않습니다.',
  '- 같은 14개 특징·log1p 목표값·HGB 300회 × Bagging 15개·seed42·동일 분할을 고정합니다.',
  '- 기존 선형 시간 가중치, 이전 tail30 가중치, 새 무가중치만 비교합니다.',
  '- 주 지표는 시간순 80/20 RMSLE입니다. 무가중치가 두 기준보다 모두 낮아야 주 비교 개선으로 판정합니다.',
  '- 4개 월별 proxy 평균도 두 기준보다 낮고 trial032 대비 3개 이상 월에서 개선돼야 일관된 로컬 개선으로 판정합니다.',
  '- Kaggle 점수 0.3735와 로컬 점수를 직접 비교하지 않습니다. 이전 로컬 0.377697의 재현 여부도 따로 보고합니다.',
  '- 결과에 맞춰 추가 후보나 기준을 바꾸지 않습니다. 유료 LLM 호출은 없습니다.']
 (OUT/'plan.ko.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
 return plan

def run():
 plan=json.loads((OUT/'plan.json').read_text(encoding='utf-8'));assert digest(dump({k:v for k,v in plan.items() if k!='plan_sha256'}).encode())==plan['plan_sha256']
 if (OUT/'attempt.json').exists():raise ValueError('Already attempted; no silent rerun')
 for f in plan['input_manifest']:assert digest(Path(f['copy']).read_bytes())==f['sha256']
 df=pd.read_csv(OUT/'inputs/train.csv');df['datetime']=pd.to_datetime(df.datetime);df=df.sort_values('datetime').reset_index(drop=True);x=feature_matrix(df);y=df['count'].to_numpy(dtype=float)
 assert len(df)==plan['rows'] and list(x.columns)==plan['feature_columns'] and np.isfinite(x.to_numpy()).all() and np.isfinite(y).all() and (y>=0).all()
 (OUT/'attempt.json').write_text(dump({'started_at':now(),'status':'running','plan_sha256':plan['plan_sha256']}),encoding='utf-8')
 result={'status':'running','created_at':now(),'plan_sha256':plan['plan_sha256'],'versions':{'python':platform.python_version(),'numpy':np.__version__,'pandas':pd.__version__,'sklearn':sklearn.__version__},'fold_results':[],'new_llm_calls':0,'original_state_writes':0,'submissions':0}
 start=perf_counter()
 try:
  with threadpool_limits(limits=2):
   for f,frozen in zip(plan['folds'],plan['split_manifest']):
    tr,va=split_fold(df,f);assert digest(tr.tobytes())==frozen['train_index_sha256'] and digest(va.tobytes())==frozen['valid_index_sha256']
    row={'name':f['name'],'n_train':len(tr),'n_valid':len(va),'train_end':str(df.datetime.iloc[tr].max()),'valid_start':str(df.datetime.iloc[va].min()),'scores':{}}
    predictions=pd.DataFrame({'datetime':df.datetime.iloc[va].astype(str).to_numpy(),'actual_count':y[va]})
    for variant in VARIANTS:
     model=Pipeline([('imputer',SimpleImputer(strategy='median')),('scaler',StandardScaler()),('model',BaggingRegressor(estimator=HistGradientBoostingRegressor(**MODEL_CONFIG),n_estimators=15,max_samples=.75,bootstrap=True,n_jobs=1,random_state=42))])
     fitargs={} if variant=='candidate_unweighted' else {'model__sample_weight':temporal_weights(df.datetime.iloc[tr],'linear_ramp_0.6_1.4' if variant=='trial032_linear' else 'tail30_boost2')}
     tick=perf_counter();model.fit(x.iloc[tr],np.log1p(y[tr]),**fitargs);pred=np.maximum(0,np.expm1(model.predict(x.iloc[va])))
     assert np.isfinite(pred).all();score=float(np.sqrt(np.mean((np.log1p(pred)-np.log1p(y[va]))**2)))
     row['scores'][variant]={'rmsle':score,'seconds':perf_counter()-tick};predictions[variant]=pred
     print(dump({'fold':f['name'],'variant':variant,'rmsle':score}),flush=True)
    predictions.to_csv(OUT/(f['name']+'-predictions.csv'),index=False)
    result['fold_results'].append(row);(OUT/'result.json').write_text(dump(result),encoding='utf-8')
  hist=result['fold_results'][0]['scores'];proxies=result['fold_results'][1:]
  means={v:float(np.mean([r['scores'][v]['rmsle'] for r in proxies])) for v in VARIANTS}
  wins=sum(r['scores']['candidate_unweighted']['rmsle']<r['scores']['trial032_linear']['rmsle'] for r in proxies)
  primary=all(hist['candidate_unweighted']['rmsle']<hist[v]['rmsle'] for v in VARIANTS[:2]);robust=primary and all(means['candidate_unweighted']<means[v] for v in VARIANTS[:2]) and wins>=3
  result.update(status='completed',decision={'primary_local_improvement':primary,'consistent_local_improvement':robust,'proxy_means':means,'proxy_wins_vs_trial032':wins,
   'historical_reproduction_difference':hist['trial032_linear']['rmsle']-plan['historical_saved_cv'],'hidden_test_improvement':'not_measured'})
 except BaseException as exc:result.update(status='failed',error_type=type(exc).__name__);raise
 finally:
  result.update(finished_at=now(),seconds=perf_counter()-start,copy_hashes_unchanged=all(digest(Path(f['copy']).read_bytes())==f['sha256'] for f in plan['input_manifest']),source_snapshot_hashes_unchanged=all(digest(Path(f['source']).read_bytes())==f['sha256'] for f in plan['input_manifest']))
  (OUT/'result.json').write_text(dump(result),encoding='utf-8');(OUT/'attempt.json').write_text(dump({'status':result['status'],'finished_at':now()}),encoding='utf-8')
 print(dump({'status':result['status'],'decision':result.get('decision'),'seconds':result['seconds']}),flush=True)
 return result

if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('stage',choices=['prepare','run']);args=parser.parse_args()
 if args.stage=='prepare':p=prepare();print(dump({'plan_sha256':p['plan_sha256'],'rows':p['rows'],'fits':p['resources']['fits'],'new_llm_calls':0}))
 else:run()
