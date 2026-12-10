import pytest
from research_knowledge.validation_budget import check_budget,BoundedProvider
from research_knowledge.store import dump


def test_call_budget_checks_before_next_call(store):
    store.put('usage',{'id':'U','kind':'provider_call','usage':{'input_tokens':90,'output_tokens':10,'total_tokens':100},'cost':{'estimated_usd':None},'analysis_id':'T','requested_model':'fixture'})
    with pytest.raises(ValueError,match='call limit'):check_budget(store,max_calls=1,stop_after_tokens=200)
    with pytest.raises(ValueError,match='threshold'):check_budget(store,max_calls=2,stop_after_tokens=100)


def test_unknown_usage_is_not_free_and_stops_next_call(store):
    store.put('usage',{'id':'U','kind':'provider_call','usage':{'input_tokens':None,'output_tokens':None,'total_tokens':None},'cost':{'estimated_usd':None},'analysis_id':'T','requested_model':'fixture'})
    with pytest.raises(ValueError,match='Missing usage'):check_budget(store,max_calls=2,stop_after_tokens=100)


def test_byte_brake_does_not_call_or_truncate():
    class Fake:
        model='fixture';last_usage={}
        def json_call(self,**kw):raise AssertionError('Must not call')
    p=BoundedProvider(Fake(),max_input_bytes=10)
    with pytest.raises(ValueError,match='byte limit'):p.json_call(content='source'*100)
    assert p.model=='fixture'


def test_bounded_provider_preserves_full_sources():
    class Fake:
        model='fixture'
        def json_call(self,**kw):return kw
    source='unmodified source '+('내용'*20)
    result=BoundedProvider(Fake(),max_input_bytes=10000).json_call(content=source)
    assert result['content']==source


def test_output_limit_validation_happens_before_client_creation():
    from research_knowledge.analysis import OpenAIProvider
    with pytest.raises(ValueError,match='Output token limit'):OpenAIProvider('fixture',api_key='fixture-not-a-key',max_output_tokens=0)


def test_progress_callback_reaches_real_provider():
    class Fake:pass
    raw=Fake();p=BoundedProvider(raw,max_input_bytes=100)
    callback=lambda:None
    p.progress_callback=callback
    assert raw.progress_callback is callback and p.progress_callback is callback


def test_approval_receipt_cannot_expand_prepared_scope():
    import importlib.util
    from pathlib import Path
    path=Path(__file__).resolve().parents[1]/'scripts/run_need_model_validation.py'
    spec=importlib.util.spec_from_file_location('runner',path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    prepared={'scope':{'max_inference_calls':5},'manifest_sha256':'fixture'}
    with pytest.raises(ValueError):m.verify_receipt({'direct_user_response':'진행해','scope':prepared['scope'],'manifest_sha256':'fixture'},prepared)
    with pytest.raises(ValueError):m.verify_receipt({'direct_user_response':m.APPROVAL,'scope':{'max_inference_calls':6},'manifest_sha256':'fixture'},prepared)
    m.verify_receipt({'direct_user_response':m.APPROVAL,'scope':prepared['scope'],'manifest_sha256':'fixture'},prepared)


def test_typed_recheck_authorization_is_bound_to_revision_and_exact_scope():
    import importlib.util
    from pathlib import Path
    path=Path(__file__).resolve().parents[1]/'scripts/run_need_model_validation.py'
    spec=importlib.util.spec_from_file_location('recheck_runner',path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    p={'scope':{'max_inference_calls':5},'manifest_sha256':'fixture','validation_revision':'typed-condition-recheck'}
    receipt={'direct_user_response':'고비용 LLM 사용해도 되니까 다음 진행해봐','scope':p['scope'],'manifest_sha256':'fixture'}
    m.verify_receipt(receipt,p)
    with pytest.raises(ValueError):m.verify_receipt(receipt,{k:v for k,v in p.items() if k!='validation_revision'})
    with pytest.raises(ValueError):m.verify_receipt(dict(receipt,scope={'max_inference_calls':6}),p)


def test_scoped_validation_continuation_needs_prior_paid_context_and_exact_scope():
    import importlib.util
    from pathlib import Path
    path=Path(__file__).resolve().parents[1]/'scripts/run_scoped_need_validation.py'
    spec=importlib.util.spec_from_file_location('scoped_validation',path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    p={'scope':{'max_inference_calls':3},'manifest_sha256':'fixture'}
    r={'direct_user_response':'좋아 진행해봐','prior_explicit_paid_permission':'고비용 LLM 사용해도 되니까 다음 진행해봐','scope':p['scope'],'manifest_sha256':'fixture'}
    m.verify_receipt(r,p)
    with pytest.raises(ValueError):m.verify_receipt({k:v for k,v in r.items() if k!='prior_explicit_paid_permission'},p)
    with pytest.raises(ValueError):m.verify_receipt(dict(r,scope={'max_inference_calls':4}),p)


def test_preflight_rejection_does_not_reserve_usage_or_create_provider_task(store,seeded):
    from test_insights import setup,Fake
    from research_knowledge.insights import extract_insights
    b,r=setup(store,seeded);raw=Fake();provider=BoundedProvider(raw,max_input_bytes=1)
    with pytest.raises(ValueError,match='byte limit'):extract_insights(store,b['id'],request_id=r['id'],provider=provider)
    assert not raw.calls and not store.all('usage') and not store.all('task')
    assert store.get('request',r['id'])['usage']['calls']==0
