from copy import deepcopy
import json
import pytest
from research_knowledge.analysis import analyze
from research_knowledge.critique import critique_analysis
from research_knowledge.review import planning_hypotheses
from research_knowledge.telemetry import usage_report
from test_analysis import Provider
from test_planning import assessment


class Critic:
    model='test-model'
    last_metadata={}
    last_usage={}
    def __init__(self,assessment,mutate=None):self.assessment=assessment;self.mutate=mutate
    def json_call(self,**kwargs):
        payload=json.loads(kwargs['content'][0]['text']);a=payload['analysis'];e=payload['source_evidence'][0]
        out={'claim_audit':[{'claim_id':c['id'],'verdict':'supported','reason':'Fixture audit, not real source truth',
                            'evidence_id':e['id'],'quote':e['text'][:50]} for c in a['claims']],
             'assessment':deepcopy(self.assessment),'blocking_issues':[],'additional_reading_required':[],
             'standalone_audit_safe':True,'safety_rationale':'Fixture standalone scope'}
        if self.mutate:self.mutate(out)
        return out,{'input_tokens':60,'output_tokens':40}


def test_automated_critique_is_tracked_without_forging_human_approval(store,seeded,context,assessment):
    p,e,r=seeded
    a=analyze(store,p['id'],r['id'],context,provider=Provider(),use_external=True)
    result=critique_analysis(store,a['id'],request_id=r['id'],provider=Critic(assessment),protocol={'purpose':'standalone test'})
    assert result['status']=='completed' and result['protocol_sha256']
    assert store.all('plan_draft')[0]['origin']=='model_critical_review_unverified'
    assert planning_hypotheses(store)==[] and store.all('review')==[] and store.all('plan_review')==[]
    assert usage_report(store)['by_stage']['critical_review']['provider_calls']==1


@pytest.mark.parametrize('mutate',[
    lambda out:out['claim_audit'].clear(),
    lambda out:out['claim_audit'][0].update(quote='A fabricated quotation must not pass'),
    lambda out:out['claim_audit'][0].update(evidence_id='outside source'),
    lambda out:out['blocking_issues'].append('Unresolved blocker'),
])
def test_invalid_critical_review_does_not_create_executable_plan(store,seeded,context,assessment,mutate):
    p,e,r=seeded;a=analyze(store,p['id'],r['id'],context,provider=Provider(),use_external=True)
    result=critique_analysis(store,a['id'],request_id=r['id'],provider=Critic(assessment,mutate),protocol={'purpose':'standalone test'})
    assert result['status']=='failed' and 'output' not in result
    assert store.all('plan_draft')==[] and store.all('audit_protocol')==[]


def test_critique_receives_full_hypotheses_and_closed_claim_ids(store,seeded,context,assessment):
    p,e,r=seeded
    a=analyze(store,p['id'],r['id'],context,provider=Provider(),use_external=True)
    class Inspect(Critic):
        def json_call(self,**kwargs):
            payload=json.loads(kwargs['content'][0]['text'])
            assert payload['hypothesis_records'][0]['id']==a['hypotheses'][0]
            assert payload['hypothesis_records'][0]['change']=='One feature'
            accepted=payload['accepted_claim_ids']
            audit=kwargs['schema']['properties']['claim_audit']
            assert audit['minItems']==audit['maxItems']==len(accepted)
            assert audit['items']['properties']['claim_id']['enum']==accepted
            assert 'blocking_issues is nonempty' in kwargs['instructions']
            return super().json_call(**kwargs)
    result=critique_analysis(store,a['id'],request_id=r['id'],provider=Inspect(assessment),protocol={'purpose':'fixture'})
    assert result['status']=='completed'
