from copy import deepcopy
import numpy as np
import pandas as pd
import pytest
from research_knowledge.experiment import feature_matrix,temporal_weights,split_fold,create_audit_protocol,run_audit
from research_knowledge.store import dump,digest


def test_features_exclude_targets_and_preserve_original_cyclic_order():
    frame=pd.DataFrame({'datetime':['2012-01-01 00:00:00','2012-07-01 06:00:00'],
                        **{k:[1.,2.] for k in ['season','holiday','workingday','weather','temp','atemp','humidity','windspeed']},
                        'count':[100,200],'casual':[50,60],'registered':[50,140]})
    x=feature_matrix(frame)
    assert list(x.columns)==['season','holiday','workingday','weather','temp','atemp','humidity','windspeed','dt_year','dt_dayofweek','hr_sin','hr_cos','mon_sin','mon_cos']
    assert not {'count','casual','registered'} & set(x.columns)
    assert x['hr_sin'].iloc[0]==0 and x['hr_sin'].iloc[1]==pytest.approx(1)


def test_weights_depend_only_on_training_time_and_normalize():
    times=pd.Series(pd.date_range('2012-01-01',periods=10,freq='h'))
    linear=temporal_weights(times,'linear_ramp_0.6_1.4');tail=temporal_weights(times,'tail30_boost2')
    assert np.allclose(linear,np.linspace(.6,1.4,10))
    assert tail.mean()==pytest.approx(1) and tail[-1]/tail[0]==pytest.approx(2)
    shuffled=times.iloc[[2,1,0,3,4,5,6,7,8,9]]
    assert np.allclose(temporal_weights(shuffled,'linear_ramp_0.6_1.4')[:3],linear[[2,1,0]])


def test_monthly_proxy_never_uses_future_labels():
    frame=pd.DataFrame({'datetime':pd.date_range('2012-02-01', '2012-03-19',freq='h')})
    spec={'type':'monthly_proxy','month':'2012-03','training_cutoff_day':15,'validation_days':[16,17,18,19]}
    train,valid=split_fold(frame,spec)
    assert frame.iloc[train]['datetime'].max()<frame.iloc[valid]['datetime'].min()
    assert set(frame.iloc[valid]['datetime'].dt.day).issubset({16,17,18,19})
    frame.loc[2,'datetime']=frame.loc[1,'datetime']
    with pytest.raises(ValueError):split_fold(frame,spec)


def test_hold_review_cannot_be_used_to_train(store):
    store.put('analysis',{'id':'A','paper_id':'P'})
    store.put('task',{'id':'T','stage':'critical_review','status':'completed','paper_id':'P','analysis_id':'A',
                      'output':{'standalone_audit_safe':False,'blocking_issues':['missing evidence'],'assessment':{'decision':'hold'}}})
    spec={'purpose':'standalone_validation_audit','user_authorization':'Explicit isolated audit','candidates':['linear_ramp_0.6_1.4','tail30_boost2'],
          'folds':[{'name':'x'}]}
    with pytest.raises(ValueError,match='did not recommend'):create_audit_protocol(store,spec,analysis_id='A',critique_task_id='T')
    assert store.all('audit_protocol')==[]


def test_critique_is_bound_to_exact_protocol_and_output_path(store,tmp_path):
    spec={'purpose':'standalone_validation_audit','user_authorization':'Explicit isolated audit','candidates':['linear_ramp_0.6_1.4','tail30_boost2'],
          'folds':[{'name':'x'}]}
    store.put('analysis',{'id':'A','paper_id':'P'})
    task={'id':'T','stage':'critical_review','status':'completed','paper_id':'P','analysis_id':'A','protocol_sha256':digest(dump(spec).encode()),
          'output':{'standalone_audit_safe':True,'blocking_issues':[],'assessment':{'decision':'candidate'}}}
    store.put('task',task)
    wrong=deepcopy(spec);wrong['folds'].append({'name':'after-seeing-results'})
    with pytest.raises(ValueError,match='differs'):create_audit_protocol(store,wrong,analysis_id='A',critique_task_id='T')
    protocol=create_audit_protocol(store,spec,analysis_id='A',critique_task_id='T')
    outside=tmp_path/'outside.csv';outside.write_text('x\n1\n',encoding='utf-8')
    with pytest.raises(ValueError,match='independent copy'):run_audit(store,protocol['id'],train_csv=outside)

def test_real_fit_on_synthetic_fixture_preserves_scope_and_records_learning(store):
    from research_knowledge.experiment import MODEL_CONFIG
    times=pd.date_range('2012-01-01',periods=240,freq='h')
    frame=pd.DataFrame({'datetime':times,**{c:np.linspace(1,2,240) for c in ['season','holiday','workingday','weather','temp','atemp','humidity','windspeed']},
                        'count':50+20*np.sin(np.arange(240)*2*np.pi/24)})
    path=store.root/'fixture.csv';frame.to_csv(path,index=False)
    spec={'purpose':'standalone_validation_audit','user_authorization':'Synthetic test fixture only, not human paper review',
          'candidates':['linear_ramp_0.6_1.4','tail30_boost2'],'folds':[{'name':'historical_80_20','type':'chronological_fraction','fraction':.8}],
          'dataset_sha256':digest(path.read_bytes()),'fixed_model_config':dict(MODEL_CONFIG),'experiment_id':'synthetic_fixture_not_bike_case'}
    store.put('analysis',{'id':'A-fixture','paper_id':'P-fixture'})
    task={'id':'T-fixture','stage':'critical_review','status':'completed','paper_id':'P-fixture','analysis_id':'A-fixture','protocol_sha256':digest(dump(spec).encode()),
          'origin':'synthetic_fixture_not_model_review','output':{'standalone_audit_safe':True,'blocking_issues':[],'assessment':{'decision':'candidate'}}}
    store.put('task',task)
    protocol=create_audit_protocol(store,spec,analysis_id='A-fixture',critique_task_id='T-fixture')
    result=run_audit(store,protocol['id'],train_csv=path)
    assert result['status']=='completed' and result['input_copy_unchanged']
    assert len(result['fold_results'][0]['scores'])==2
    assert result['submissions']==0 and result['original_state_writes']==0
    assert store.all('audit_learning')[0]['paper_claims_promoted'] is False
    with pytest.raises(ValueError,match='already exists'):run_audit(store,protocol['id'],train_csv=path)
