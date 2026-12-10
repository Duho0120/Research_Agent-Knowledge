import pytest
from research_knowledge.approval import create_request,ApprovalRequired,decide
from research_knowledge.discovery import discover,screen_candidates
from research_knowledge.telemetry import usage_report

def screening_context():
    from test_search_workflow import assessment
    a=assessment();a['reading_value_context']['questions'][0]['question']='time series CV'
    return {'experiment_id':'fixture','reading_value_context':a['reading_value_context']}


def request(store,origin='user',max_calls=2):
    return create_request(store,origin=origin,operation='search',question='time series CV',reason='Research',
                          intent='Find related papers' if origin=='user' else None,external=True,model='gpt-5.5',max_calls=max_calls,max_images=0)


def fixture_transport(url):
    return {'message':{'items':[{'DOI':'10.1000/fixture','title':['Fixture paper, not real'],'type':'journal-article','published':{'date-parts':[[2020]]}},
                                {'DOI':'10.1000/fixture','title':['Duplicate']},{'title':['Missing DOI']}]}}


def test_agent_request_cannot_search_without_human_decision(store):
    req=request(store,origin='agent');calls=[]
    with pytest.raises(ApprovalRequired):discover(store,req['id'],query=req['question'],transport=lambda u:calls.append(u))
    assert calls==[] and store.all('discovery')==[] and store.all('usage')==[]
    decide(store,req['id'],approve=True,note='User approved this search')
    assert discover(store,req['id'],query=req['question'],transport=fixture_transport)['status']=='completed'


def test_scope_and_failure_are_durable(store):
    req=request(store,max_calls=1)
    with pytest.raises(ValueError):discover(store,req['id'],query='outside approved question',transport=fixture_transport)
    def timeout(url):raise TimeoutError('not stored')
    result=discover(store,req['id'],query=req['question'],transport=timeout)
    assert result['status']=='failed' and store.get('request',req['id'])['usage']['calls']==1
    with pytest.raises(ApprovalRequired):discover(store,req['id'],query=req['question'],transport=fixture_transport)


def test_metadata_dedup_and_accounting(store):
    req=request(store)
    d=discover(store,req['id'],query=req['question'],transport=fixture_transport)
    assert len(d['candidates'])==1 and not store.all('candidate')[0]['full_text_read']
    report=usage_report(store,request_id=req['id'])
    assert report['provider_calls']==0 and report['local_cache_hits']==0 and len(report['external_services'])==1


class ScreenProvider:
    model='gpt-5.5'
    last_metadata={'response_model':'gpt-5.5','service_tier':'default'}
    last_usage={}
    def json_call(self,**kwargs):
        import json
        payload=json.loads(kwargs['content'][0]['text'])
        return {'decisions':[{'candidate_id':c['id'],'decision':'inspect_full_text','reason':'Title relevance only','version_warning':'Verify version','reading_value':{'verdict':'needs_brief_check','question_id':'Q-current','comparison':'unknown','expected_contributions':[],
                 'delta':'Only title is available; added value remains unknown','context_refs':[],'metadata_fields':['title'],
                 'check_question':'Check the abstract against current conditions','stop_if':'Stop if no added value','reason':'Synthetic fixture','claim_status':'metadata_hypothesis_not_verified'}} for c in payload['candidates']],
                'limitations':['Fixture screening']},{'input_tokens':30,'output_tokens':20,'input_tokens_details':{'cached_tokens':0}}


def test_screening_is_tracked_and_does_not_promote_to_read(store):
    req=request(store);d=discover(store,req['id'],query=req['question'],transport=fixture_transport)
    task=screen_candidates(store,d['id'],request_id=req['id'],provider=ScreenProvider(),experiment_context=screening_context())
    assert task['status']=='completed' and not task['planning_eligible']
    assert store.all('candidate')[0]['status']=='metadata_candidate_not_read'
    assert usage_report(store,request_id=req['id'])['provider_calls']==1


def test_screening_cannot_invent_papers(store):
    req=request(store);d=discover(store,req['id'],query=req['question'],transport=fixture_transport)
    class Invents(ScreenProvider):
        def json_call(self,**kw):
            out,u=super().json_call(**kw);out['decisions'][0]['candidate_id']='invented';return out,u
    task=screen_candidates(store,d['id'],request_id=req['id'],provider=Invents(),experiment_context=screening_context())
    assert task['status']=='failed' and 'output' not in task
    assert store.all('usage')[-1]['status'] in {'invalid_output','completed'}


def test_empty_discovery_stops_without_screening_or_generated_insights(store):
    req=request(store);called=[]
    def empty(url):
        called.append(url);return {'message':{'items':[]}}
    result=discover(store,req['id'],query=req['question'],transport=empty)
    assert result['status']=='completed' and result['returned_candidates']==0
    assert result['candidates']==[] and len(called)==1
    assert not store.all('task') and not store.all('research_insight') and not store.all('hypothesis')
    assert usage_report(store,request_id=req['id'])['provider_calls']==0


def test_all_rejected_metadata_does_not_generate_ideas_or_repeat_search(store):
    req=request(store);called=[]
    def track(url):called.append(url);return fixture_transport(url)
    d=discover(store,req['id'],query=req['question'],transport=track)
    class Rejects(ScreenProvider):
        def json_call(self,**kw):
            output,u=super().json_call(**kw)
            for row in output['decisions']:
                row.update(decision='reject',reason='Title/metadata do not address the experiment question')
            return output,u
    task=screen_candidates(store,d['id'],request_id=req['id'],provider=Rejects(),experiment_context=screening_context())
    assert task['status']=='completed' and all(r['decision']=='reject' for r in task['output']['decisions'])
    assert len(called)==1 and len(store.all('discovery'))==1
    assert not store.all('research_insight') and not store.all('hypothesis') and not store.all('followup')
    assert store.all('candidate')[0]['status']=='metadata_candidate_not_read'