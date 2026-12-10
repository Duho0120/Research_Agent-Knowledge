from copy import deepcopy
import pytest
from research_knowledge.analysis import analyze
from research_knowledge.revalidation import revalidate_recorded_analysis
from research_knowledge.telemetry import usage_report
from research_knowledge.store import dump


def setup_failed(store,seeded,context,*,ambiguous=False,dangling=False):
    paper,e,req=seeded
    other=deepcopy(e);other.update(id='E-other',page=2,text='Distinct experimental results baseline accuracy under a second validation protocol.')
    store.put('evidence',other)
    class Recorded:
        last_metadata={'response_status':'completed','response_model':'test-model','service_tier':'default'}
        last_usage={}
        def analyze(self,*args):
            return {'claims':[{'scope':'paper_only','conditions':'fixture','text':'Same paper statement','quote':other['text'],'evidence_id':e['id']},
                              {'scope':'paper_only','conditions':'fixture','text':'Retained paper statement','quote':e['text'],'evidence_id':e['id']},
                              {'scope':'paper_only','conditions':'fixture','text':'Unsupported and excluded','quote':'Missing source quotation entirely absent','evidence_id':e['id']}],
                    'hypotheses':[{'title':'test','change':'test','conditions':'test','test':'test','reject_if':'test','evidence_ids':['E-other' if dangling else e['id']]}],
                    'visual_observations':[],'limitations':[],
                    'application_interpretations':[],'paper_review':{'research_question':'test','method_summary':'test','main_findings':'test','applicability_limits':'test','unreviewed_components':[]},
                    'additional_reading_required':[]},{'input_tokens':100,'output_tokens':50}
    a=analyze(store,paper['id'],req['id'],context,provider=Recorded(),use_external=True)
    # This fixture models the immutable selected input recorded for the completed call.
    a['selected_evidence_ids'].append('E-other')
    if ambiguous:
        dupe=dict(other,id='E-duplicate');store.put('evidence',dupe);a['selected_evidence_ids'].append(dupe['id'])
    store.put('analysis',a)
    return a,req


def test_exact_rebinding_exclusion_and_parent_preservation(store,seeded,context):
    a,req=setup_failed(store,seeded,context)
    before=dump(store.get('analysis',a['id']));budget=store.get('request',req['id'])['usage']
    rv=revalidate_recorded_analysis(store,a['id'])
    assert rv['status']=='revalidated_unverified' and rv['retained_claims']==2
    assert len(rv['source_corrections'])==1 and len(rv['rejected_claims'])==1
    derived=store.get('analysis',rv['derived_analysis_id'])
    assert derived['claims'][0]['evidence_id']=='E-other'
    assert derived['claims'][0]['quote']==store.get('evidence','E-other')['text']
    assert not derived['planning_eligible'] and not store.all('review')
    assert before==dump(store.get('analysis',a['id']))
    assert budget==store.get('request',req['id'])['usage']
    report=usage_report(store,experiment_id=context['experiment_id'])
    assert report['provider_calls']==1 and report['tokens']['total_tokens'] is None
    assert report['cost']['untracked_legacy_analyses']==0
    with pytest.raises(ValueError,match='Already revalidated'):revalidate_recorded_analysis(store,a['id'])


def test_ambiguous_or_absent_quotes_are_excluded_not_fuzzy_repaired(store,seeded,context):
    a,_=setup_failed(store,seeded,context,ambiguous=True)
    rv=revalidate_recorded_analysis(store,a['id'])
    assert rv['retained_claims']==1 and len(rv['source_corrections'])==0 and len(rv['rejected_claims'])==2


def test_removed_support_cannot_approve_hypothesis(store,seeded,context):
    a,_=setup_failed(store,seeded,context,ambiguous=True,dangling=True)
    rv=revalidate_recorded_analysis(store,a['id'])
    assert rv['status']=='rejected'
    assert rv['diagnostic']['reason_code']=='hypothesis_source_not_claim_supported'
    assert store.all('hypothesis')==[]
    assert len(store.all('analysis'))==1


def test_does_not_accept_untracked_failure(store,seeded,context):
    a,_=setup_failed(store,seeded,context)
    call=store.get('usage',a['usage_id']);call['response_status']='incomplete';store.put('usage',call)
    with pytest.raises(ValueError,match='completed, tracked'):revalidate_recorded_analysis(store,a['id'])


def test_wiki_has_lineage_but_not_rejected_raw_content(store,seeded,context,tmp_path):
    from research_knowledge.wiki import export_wiki
    a,_=setup_failed(store,seeded,context)
    rv=revalidate_recorded_analysis(store,a['id'])
    export_wiki(store,tmp_path/'vault')
    page=(tmp_path/'vault'/'analyses'/(rv['derived_analysis_id']+'.md')).read_text(encoding='utf-8')
    assert a['id'] in page and '로컬 출처 재검토 이력' in page
    assert 'Unsupported and excluded' not in page and 'Missing source quotation entirely absent' not in page
