from types import SimpleNamespace as NS
import pytest
from research_knowledge.analysis import OpenAIProvider, analyze
from research_knowledge.transport import StreamInterruptedError, StreamDeadlineError, bind_progress
from research_knowledge.telemetry import new_call


class FakeStream:
    def __init__(self, events):
        self.events=events;self.closed=False
        self.response=NS(headers={'x-request-id':'req-stream','Authorization':'SECRET'})
    def __enter__(self):return self
    def __exit__(self,*args):self.closed=True
    def __iter__(self):
        for event in self.events:
            if isinstance(event,BaseException):raise event
            yield event


def response(status='completed',text='{"ok":true}'):
    return NS(id='resp-stream',model='gpt-5.5',status=status,service_tier='default',output_text=text,
              usage=NS(model_dump=lambda:{'input_tokens':100,'output_tokens':10,'total_tokens':110,'input_tokens_details':{'cached_tokens':0}}) if status!='in_progress' else None)


def provider(events):
    p=OpenAIProvider.__new__(OpenAIProvider);p.model='gpt-5.5';p.streaming=True;p.stream_deadline_seconds=600
    stream=FakeStream(events);calls=[]
    def create(**kwargs):calls.append(kwargs);return stream
    p.client=NS(responses=NS(create=create))
    return p,stream,calls


def invoke(p):return p.json_call(instructions='test',content=[],schema={},name='fixture')


def test_stream_success_records_id_before_completion_and_no_text_in_progress(store):
    events=[NS(type='response.created',response=response('in_progress')),
            NS(type='response.output_text.delta',delta='SECRET content'),
            NS(type='response.completed',response=response())]
    p,stream,calls=provider(events)
    call=new_call(request_id='R',paper_id='P',experiment_id='X',analysis_id='A',model='gpt-5.5',images=0,attempt=1)
    restore=bind_progress(p,store,call)
    out,usage=invoke(p);restore()
    saved=store.get('usage',call['id'])
    assert out=={'ok':True} and usage['input_tokens']==100
    assert p.last_metadata['provider_request_id']=='req-stream'
    assert saved['usage']['total_tokens']==110
    assert saved['response_id']=='resp-stream' and saved['provider_request_id']=='req-stream'
    assert saved['transport_progress']['state']=='completed'
    assert 'SECRET' not in str(saved)
    assert len(calls)==1 and calls[0]['stream'] is True and calls[0]['store'] is False and stream.closed


@pytest.mark.parametrize('ending',[[],[RuntimeError('sensitive network text')], [NS(type='error',message='secret')]])
def test_stream_disconnect_never_accepts_partial_output_or_retries(ending):
    p,stream,calls=provider([NS(type='response.created',response=response('in_progress'))]+ending)
    with pytest.raises((StreamInterruptedError,RuntimeError)):invoke(p)
    assert p.last_metadata['response_id']=='resp-stream'
    assert p.last_metadata['transport_progress']['state']=='interrupted'
    assert p.last_usage=={} and len(calls)==1 and stream.closed


@pytest.mark.parametrize('status',['failed','incomplete'])
def test_failed_terminal_keeps_usage_without_accepting_output(status):
    p,stream,calls=provider([NS(type='response.'+status,response=response(status))])
    with pytest.raises(StreamInterruptedError):invoke(p)
    assert p.last_usage['input_tokens']==100 and stream.closed


def test_deadline_closes_stream_without_retry():
    p,stream,calls=provider([NS(type='response.created',response=response('in_progress'))]);p.stream_deadline_seconds=-1
    with pytest.raises(StreamDeadlineError):invoke(p)
    assert stream.closed and len(calls)==1


@pytest.mark.parametrize('name,expected',[
    ('research_candidate_screening','low'),('paper_screening','low'),
    ('research_query_generation','low'),('paper_source_identity','low'),
    ('paper_deep_reading','medium'),('experiment_insight_extraction','medium')])
def test_reasoning_effort_is_lowered_only_for_classification_stages(name,expected):
    p,stream,calls=provider([NS(type='response.completed',response=response())]);p.reasoning_effort='medium'
    p.json_call(instructions='test',content=[],schema={},name=name)
    assert calls[0]['reasoning']=={'effort':expected}


def test_reasoning_effort_override_never_enables_reasoning_for_a_non_reasoning_provider():
    p,stream,calls=provider([NS(type='response.completed',response=response())])
    p.json_call(instructions='test',content=[],schema={},name='research_candidate_screening')
    assert 'reasoning' not in calls[0]


def test_completed_bad_json_keeps_usage():
    p,stream,calls=provider([NS(type='response.completed',response=response(text='broken'))])
    with pytest.raises(ValueError):invoke(p)
    assert p.last_usage['total_tokens']==110 and p.last_metadata['transport_progress']['state']=='completed'


def test_response_created_then_disconnect_is_provider_failure_not_invalid_output(store,seeded,context):
    paper,_,req=seeded
    p,stream,calls=provider([NS(type='response.created',response=response('in_progress'))]);p.model='test-model'
    a=analyze(store,paper['id'],req['id'],context,provider=p,use_external=True)
    call=store.get('usage',a['usage_id'])
    assert a['status']=='failed' and call['status']=='provider_failed'
    assert call['response_id']=='resp-stream' and call['usage']['input_tokens'] is None
    assert call['cost']['estimated_usd'] is None and call['transport_progress']['state']=='interrupted'
