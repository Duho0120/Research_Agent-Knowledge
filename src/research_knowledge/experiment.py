"""Bike-only historical time-weight audits; not a general experiment executor.

Generic task execution uses isolated_trials with an explicitly supplied trusted
local adapter. No original-agent connection or submissions.
"""
from __future__ import annotations
from copy import deepcopy
from pathlib import Path
from time import perf_counter
from .store import uid,now,digest,dump

BIKE_AUDIT_ADAPTER='bike_temporal_weight_audit_v1'

BASE_FEATURES=['season','holiday','workingday','weather','temp','atemp','humidity','windspeed']
MODEL_CONFIG={'loss':'poisson','random_state':42,'learning_rate':0.05,'max_leaf_nodes':63,'min_samples_leaf':10,'max_iter':300,'l2_regularization':0.1}
CANDIDATES=['linear_ramp_0.6_1.4','tail30_boost2']


def feature_matrix(df):
    import numpy as np
    import pandas as pd
    if any(c not in df for c in BASE_FEATURES+['datetime']):raise ValueError('Required Bike features missing')
    dt=pd.to_datetime(df['datetime'],errors='raise')
    x=df[BASE_FEATURES].copy().reset_index(drop=True)
    x['dt_year']=dt.dt.year.to_numpy();x['dt_dayofweek']=dt.dt.dayofweek.to_numpy()
    x['hr_sin']=np.sin(2*np.pi*dt.dt.hour.to_numpy()/24);x['hr_cos']=np.cos(2*np.pi*dt.dt.hour.to_numpy()/24)
    x['mon_sin']=np.sin(2*np.pi*dt.dt.month.to_numpy()/12);x['mon_cos']=np.cos(2*np.pi*dt.dt.month.to_numpy()/12)
    return x


def temporal_weights(times,candidate):
    import numpy as np
    import pandas as pd
    n=len(times)
    if not n:raise ValueError('Cannot weight an empty training fold')
    order=np.argsort(pd.to_datetime(times).to_numpy(dtype='datetime64[ns]'))
    if candidate=='linear_ramp_0.6_1.4':
        rank=np.empty(n,dtype=float);rank[order]=np.arange(n,dtype=float)
        weights=float(0.6)+(float(1.4)-float(0.6))*(rank/float(max(n-1,1)))
    elif candidate=='tail30_boost2':
        weights=np.ones(n,dtype=float);cut=int(np.floor(0.70*n));weights[order[cut:]]=2.0
    else:raise ValueError('Unknown fixed candidate')
    weights *= n / float(np.sum(weights))
    return weights


def split_fold(df,spec):
    import numpy as np
    import pandas as pd
    dt=pd.to_datetime(df['datetime'],errors='raise')
    if not dt.is_monotonic_increasing or dt.duplicated().any():raise ValueError('Strictly ordered unique timestamps required')
    if spec['type']=='chronological_fraction':
        if spec.get('fraction')!=0.8:raise ValueError('Historical audit uses fixed 80/20 split')
        cut=int(len(df)*0.8);train=np.arange(cut);valid=np.arange(cut,len(df))
    elif spec['type']=='monthly_proxy':
        if spec.get('training_cutoff_day')!=15 or spec.get('validation_days')!=[16,17,18,19]:raise ValueError('Monthly proxy definition differs from preregistered design')
        start=pd.Timestamp(spec['month']+'-16');end=pd.Timestamp(spec['month']+'-20')
        train=np.flatnonzero((dt<start).to_numpy());valid=np.flatnonzero(((dt>=start)&(dt<end)).to_numpy())
    else:raise ValueError('Unsupported fold type')
    if not len(train) or not len(valid) or dt.iloc[train].max()>=dt.iloc[valid].min():raise ValueError('Empty or leaking chronological fold')
    if set(train)&set(valid):raise ValueError('Training/validation overlap')
    return train,valid


def create_audit_protocol(store,spec,*,analysis_id,critique_task_id):
    if spec.get('purpose')!='standalone_validation_audit' or not isinstance(spec.get('user_authorization'),str) or not spec['user_authorization'].strip():
        raise ValueError('Explicit user-authorized standalone scope required')
    if spec.get('candidates')!=CANDIDATES or len(spec.get('folds',[]))>6 or not spec.get('folds'):
        raise ValueError('Fixed two-candidate audit with at most six predeclared folds required')
    task=store.get('task',critique_task_id)
    if task.get('stage')!='critical_review' or task['status']!='completed' or (task['paper_id']!=store.get('analysis',analysis_id)['paper_id'] or task.get('analysis_id')!=analysis_id):
        raise ValueError('Completed source-linked critical review required')
    output=task['output']
    if not output.get('standalone_audit_safe') or output.get('blocking_issues') or output['assessment']['decision']!='candidate':
        raise ValueError('Critical review did not recommend this standalone audit; preserve hold/revise/reject')
    # Bind the reviewed protocol, not merely a paper ID. A different fold/design requires fresh review.
    protocol_hash=digest(dump(spec).encode())
    if task.get('protocol_sha256')!=protocol_hash:
        raise ValueError('Protocol differs from critically reviewed design')
    record={'id':uid('AP'),'analysis_id':analysis_id,'critique_task_id':critique_task_id,'spec':deepcopy(spec),
            'protocol_sha256':protocol_hash,'created_at':now(),'status':'authorized_standalone_only',
            'authorization_origin':'explicit_user_request_not_human_source_review','original_integration_permitted':False}
    return store.put('audit_protocol',record)


def run_audit(store,protocol_id,*,train_csv):
    import numpy as np
    import pandas as pd
    import sklearn
    from sklearn.ensemble import BaggingRegressor,HistGradientBoostingRegressor
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler
    from threadpoolctl import threadpool_limits
    protocol=store.get('audit_protocol',protocol_id)
    if protocol.get('status')!='authorized_standalone_only' or protocol.get('original_integration_permitted'):
        raise ValueError('Standalone execution authorization required')
    # Recheck source audit and exact design before any fit; never use original agent state.
    spec=protocol['spec'];task=store.get('task',protocol['critique_task_id'])
    if task.get('status')!='completed' or not task.get('output',{}).get('standalone_audit_safe') or task['output']['assessment']['decision']!='candidate' or task.get('protocol_sha256')!=digest(dump(spec).encode()):
        raise ValueError('Reviewed protocol no longer eligible')
    path=Path(train_csv).resolve()
    if not path.is_relative_to(store.root):raise ValueError('Training must use an independent copy inside this store')
    if any(r.get('protocol_id')==protocol_id and r.get('status')=='completed' for r in store.all('audit_result')):
        raise ValueError('Completed audit already exists; inspect it rather than rerun silently')
    before=digest(path.read_bytes())
    if spec.get('dataset_sha256')!=before or spec.get('fixed_model_config')!=MODEL_CONFIG:
        raise ValueError('Input data or fixed model differs from the preregistered protocol')
    df=pd.read_csv(path);df['datetime']=pd.to_datetime(df['datetime'],errors='raise');df=df.sort_values('datetime').reset_index(drop=True)
    if 'count' not in df or df['count'].isna().any() or (df['count']<0).any():raise ValueError('Nonnegative labeled targets required')
    if set(df['datetime'].dt.day)-set(range(1,20)):raise ValueError('Unexpected label calendar; this protocol is for days1-19 data')
    folds=[(f,*split_fold(df,f)) for f in spec['folds']]
    x=feature_matrix(df);y=df['count'].to_numpy(dtype=float)
    record={'id':uid('AR'),'protocol_id':protocol_id,'analysis_id':protocol['analysis_id'],'experiment_id':spec['experiment_id'],
            'created_at':now(),'status':'running','source_sha256':before,'protocol_sha256':protocol['protocol_sha256'],
            'numpy_version':np.__version__,'pandas_version':pd.__version__,'sklearn_version':sklearn.__version__,
            'model_config':dict(MODEL_CONFIG),'feature_columns':list(x.columns),'fold_results':[],
            'resource_limits':{'bagging_n_jobs':1,'native_threads':2},
            'execution_only_changes':['Original n_jobs=-1 is capped at1 and native threads at2 to bound CPU usage; model parameters and candidates are unchanged'],
            'verification':'computed_standalone_observations_not_global_method_claim','submissions':0,'original_state_writes':0}
    store.put('audit_result',record);started=perf_counter()
    try:
        with threadpool_limits(limits=2):
            for fold,train,valid in folds:
                row={'name':fold['name'],'n_train':len(train),'n_valid':len(valid),
                     'train_end':str(df['datetime'].iloc[train].max()),'valid_start':str(df['datetime'].iloc[valid].min()),
                     'valid_end':str(df['datetime'].iloc[valid].max()),'scores':{}}
                for candidate in CANDIDATES:
                    model=Pipeline([('imputer',SimpleImputer(strategy='median')),('scaler',StandardScaler()),
                        ('model',BaggingRegressor(estimator=HistGradientBoostingRegressor(**MODEL_CONFIG),n_estimators=15,max_samples=.75,bootstrap=True,n_jobs=1,random_state=42))])
                    tick=perf_counter();weights=temporal_weights(df['datetime'].iloc[train],candidate)
                    model.fit(x.iloc[train],np.log1p(y[train]),model__sample_weight=weights)
                    pred=np.maximum(0,np.expm1(model.predict(x.iloc[valid])))
                    score=float(np.sqrt(np.mean((np.log1p(pred)-np.log1p(y[valid]))**2)))
                    if not np.isfinite(score):raise ValueError('Nonfinite evaluation score')
                    row['scores'][candidate]={'rmsle':score,'fit_predict_seconds':round(perf_counter()-tick,4)}
                    print(dump({'fold':fold['name'],'candidate':candidate,'rmsle':score}),flush=True)
                row['tail_minus_linear']=row['scores'][CANDIDATES[1]]['rmsle']-row['scores'][CANDIDATES[0]]['rmsle']
                row['preferred_candidate']='tail' if row['tail_minus_linear']<0 else ('linear' if row['tail_minus_linear']>0 else 'tie')
                record['fold_results'].append(row);store.put('audit_result',record)
        record['status']='completed'
        proxies=[r for r in record['fold_results'] if r['name'].startswith('proxy_')]
        record['learning']={'id':uid('AL'),'kind':'observed_validation_sensitivity','proxy_winners':[r['preferred_candidate'] for r in proxies],
                            'rank_varies_between_proxy_months':len({r['preferred_candidate'] for r in proxies})>1,
                            'scope':'Fixed two weighting candidates, one seed, four overlapping-history proxy folds; not real test performance or significance',
                            'paper_claims_promoted':False,'original_axis_changed':False}
        store.put('audit_learning',dict(record['learning'],audit_result_id=record['id'],analysis_id=record['analysis_id']))
    except BaseException as exc:
        record.update(status='failed',error_type=type(exc).__name__);raise
    finally:
        record.update(finished_at=now(),elapsed_seconds=round(perf_counter()-started,4),input_copy_unchanged=digest(path.read_bytes())==before)
        store.put('audit_result',record)
    return record
