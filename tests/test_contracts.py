from copy import deepcopy
import pytest
from research_knowledge.contracts import full_text_evidence,coverage_record,validate_separation
from research_knowledge.analysis import analyze
from test_analysis import Provider


class V3Provider(Provider):
    contract_version=3
    def analyze(self,context,selected,image_paths):
        out,usage=super().analyze(context,selected,image_paths)
        out['claims'][0].update(scope='paper_only',conditions='Under the stated fixed validation condition')
        out['application_interpretations']=[{'text':'May inform a comparison, not a measured gain','evidence_ids':[selected[0]['id']],
                                           'context_basis':'The supplied experiment context','uncertainty':'Transfer is unverified'}]
        out['paper_review']={'research_question':'Evaluate','method_summary':'Controlled comparison','main_findings':'Unverified interpretation',
                             'applicability_limits':'Fixed conditions only','unreviewed_components':['Proof correctness']}
        out['additional_reading_required']=[]
        return out,usage


def test_full_native_text_is_not_truncated(store,seeded,context):
    p,e,r=seeded
    e['text']='Experimental results baseline accuracy. '+('Complete source sentence. '*300)
    store.save_paper(p,[e])
    class Inspect(V3Provider):
        def analyze(self,context,selected,image_paths):
            assert len(selected[0]['text'])>2400 and e['text'] in selected[0]['text']
            return super().analyze(context,selected,image_paths)
    result=analyze(store,p['id'],r['id'],context,provider=Inspect(),use_external=True,coverage_mode='full_text')
    assert result['status']=='analyzed_unverified'
    assert result['coverage']['complete_native_text_supplied'] is True
    assert result['coverage']['native_chars_fully_supplied']==len(e['text'])
    assert result['application_interpretations'][0]['origin']=='model_application_interpretation_not_paper_fact'
    assert not store.all('hypothesis')[0]['planning_eligible']


def test_partial_input_cannot_claim_complete_coverage(store,seeded):
    p,e,r=seeded;e['text']='x'*3000;store.save_paper(p,[e])
    pages=full_text_evidence(store,p['id']);pages[0]['text']=pages[0]['text'][:2400]
    coverage=coverage_record(store,p['id'],pages,mode='focused',images=[])
    assert coverage['complete_native_text_supplied'] is False and coverage['native_blocks_fully_supplied']==0


def test_missing_original_text_does_not_fall_back_to_partial_search(store,seeded):
    p,e,r=seeded
    with store.connect() as db:db.execute("DELETE FROM records WHERE kind='evidence'")
    with pytest.raises(ValueError,match='No original native'):full_text_evidence(store,p['id'])


def test_mixed_experiment_statement_fails_v3(store,seeded,context):
    p,e,r=seeded
    class Mixed(V3Provider):
        def analyze(self,*args):
            out,u=super().analyze(*args);out['claims'][0]['text']='Bike Sharing trial_033 should use a different split'
            return out,u
    result=analyze(store,p['id'],r['id'],context,provider=Mixed(),use_external=True)
    assert result['status']=='failed' and not store.all('hypothesis')
    assert store.all('usage')[0]['status']=='invalid_output'


def test_legacy_and_full_contract_caches_do_not_mix(store,seeded,context):
    p,e,r=seeded
    old=analyze(store,p['id'],r['id'],context,provider=Provider(),use_external=True)
    new=analyze(store,p['id'],r['id'],context,provider=V3Provider(),use_external=True)
    assert old['id']!=new['id'] and new['contract_version']==3 and not new.get('cached')


def test_separation_requires_explicit_context_and_uncertainty(store,seeded,context):
    p,e,r=seeded
    output,_=V3Provider().analyze(context,[e],[])
    output['application_interpretations'][0].pop('uncertainty')
    with pytest.raises(ValueError):validate_separation(output,[e])

def test_additional_reading_is_queued_without_authorizing_external_research(store,seeded):
    from research_knowledge.reading import queue_reading_needs
    p,e,r=seeded
    store.put('analysis',{'id':'A-reading','paper_id':p['id'],'experiment_id':'fixture'})
    first=queue_reading_needs(store,analysis_id='A-reading',needs=['Check the model assumptions','Check the model assumptions'])
    assert first[0]['id']==first[1]['id'] and len(store.all('reading_need'))==1
    assert first[0]['external_search_authorized'] is False
    assert store.get('request',r['id'])['usage']['calls']==0 and store.all('usage')==[]
