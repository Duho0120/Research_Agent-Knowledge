import json
from types import SimpleNamespace as NS
from research_knowledge.analysis import analyze,OpenAIProvider
from research_knowledge.diagnostics import diagnose
from research_knowledge.wiki import export_wiki
from research_knowledge.critique import critique_analysis
from test_analysis import Provider
from test_critique import Critic
from test_planning import assessment


def test_bad_quote_has_quarantined_output_and_safe_reason(store,seeded,context,tmp_path):
    p,e,r=seeded
    a=analyze(store,p['id'],r['id'],context,provider=Provider(bad=True),use_external=True)
    candidate=store.get('provider_output',a['candidate_output_id'])
    assert candidate['status']=='quarantined_unverified' and candidate['planning_eligible'] is False
    assert candidate['content']['claims'][0]['quote']=='Invented quotation rejected'
    assert a['failure_diagnostic']['reason_code']=='claim_quote_not_in_source'
    assert a['claims']==[] and not store.all('hypothesis')
    assert not store.search('Invented quotation rejected')
    export_wiki(store,tmp_path/'vault')
    assert all('Invented quotation rejected' not in f.read_text(encoding='utf-8') for f in (tmp_path/'vault').rglob('*.md'))


def test_quarantine_is_pre_validation_snapshot(store,seeded,context):
    p,e,r=seeded
    a=analyze(store,p['id'],r['id'],context,provider=Provider(),use_external=True)
    candidate=store.get('provider_output',a['candidate_output_id'])
    assert 'id' not in candidate['content']['claims'][0]
    assert a['claims'][0]['id']=='C-1'
    assert candidate['status']=='quarantined_unverified'


def test_malformed_json_preserves_completed_raw_output_and_billing(store,seeded,context):
    p,e,r=seeded
    provider=OpenAIProvider.__new__(OpenAIProvider);provider.model='test-model'
    resp=NS(output_text='BROKEN_JSON_DIAGNOSTIC',usage=NS(model_dump=lambda:{'input_tokens':10,'output_tokens':5}),
            status='completed',id='resp-fixture',model='test-model',service_tier='default')
    provider.client=NS(responses=NS(create=lambda **kwargs:resp))
    a=analyze(store,p['id'],r['id'],context,provider=provider,use_external=True)
    raw=store.get('provider_output',a['raw_output_id'])
    assert raw['content']=='BROKEN_JSON_DIAGNOSTIC'
    assert a['failure_diagnostic']['reason_code']=='json_decode_failed'
    assert a['provider_usage']['input_tokens']==10 and a['status']=='failed'


def test_arbitrary_exception_message_is_not_saved():
    d=diagnose(ValueError('SECRET_KEY never persist'), 'provider_response_or_json')
    assert d['reason_code']=='unclassified_error' and 'SECRET_KEY' not in str(d)


def test_screening_and_axis_scope_validation_messages_are_classified():
    """screening_value.py and axis_scope.py raise 40+ distinct, locally-authored validation
    messages that were never registered here, so every one of them showed up as the same
    opaque 'unclassified_error' regardless of which rule actually fired - making research_
    candidate_screening and axis-change failures impossible to tell apart after the fact."""
    from research_knowledge.diagnostics import REASONS
    samples = [
        'Reading value cites an unknown current question',
        'No-additional-value needs a documented overlap, not missing history',
        'Inspection needs potential gain or bounded confirmation',
        'Explicit axis search mode required',
        'Current-axis support needs at least one changeable target',
        'Query target is outside the current axis scope',
        'Other-axis candidates must be registered for separate review, not read as current-axis adoption',
        'Transition needs source-linked observations or paper evidence',
    ]
    for message in samples:
        assert message in REASONS, message
        d = diagnose(ValueError(message), 'task_output_validation')
        assert d['reason_code'] == REASONS[message] and d['reason_code'] != 'unclassified_error'


def test_failed_critique_keeps_candidate_without_promotion(store,seeded,context,assessment):
    p,e,r=seeded
    a=analyze(store,p['id'],r['id'],context,provider=Provider(),use_external=True)
    critic=Critic(assessment,mutate=lambda out:out['claim_audit'][0].update(quote='This is a made-up unsupported quote'))
    t=critique_analysis(store,a['id'],request_id=r['id'],provider=critic,protocol={'purpose':'fixture'})
    assert t['status']=='failed' and t['failure_diagnostic']['reason_code']=='critique_quote_not_in_source'
    assert store.get('provider_output',t['candidate_output_id'])['status']=='quarantined_unverified'
    assert store.all('plan_draft')==[] and store.all('plan_review')==[]
