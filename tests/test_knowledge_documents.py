from copy import deepcopy
import pytest
from research_knowledge.store import Store
from research_knowledge.insights import signature
from research_knowledge.candidate_lineage import register_candidate,register_insights,record_attempt,graph
from research_knowledge.knowledge_documents import document,markdown,add_editorial
from research_knowledge.round_memory import bind_knowledge,search_memory


def seed(tmp_path):
    s=Store(tmp_path)
    s.put('evidence',dict(id='E',paper_id='P',text='Calibrated confidence can guide selective abstention. Conditions require representative held-out examples.',page=4,quality='unverified'))
    idea=dict(id='I',title='Confidence-based abstention',proposed_change='Change answer acceptance threshold only',
              mechanism='Calibrate confidence then abstain below the threshold',transfer_conditions='Representative held-out text queries; frozen answer model',
              expected_benefit='Fewer unsupported answers, coverage may fall',differences='Paper labels differ from local citation judgments',
              comparison='Same queries, compare accepted-answer precision and coverage',reject_if='Coverage below fixed floor',
              paper_basis=[dict(evidence_id='E',quote='Calibrated confidence can guide selective abstention.',paper_statement='Selective abstention based on confidence')])
    insight=dict(id='RI-test',project_id='project',context=dict(project_id='project',question='Reduce unsupported citations',problem='Answer confidence is unreliable'),
                 output=dict(ideas=[idea],why='Supported mechanism'),status='draft_insights')
    s.put('research_insight',insight)
    return s,insight,idea


def test_insight_candidate_graph_retrieval_preserve_decision_fields(tmp_path):
    s,insight,idea=seed(tmp_path)
    key=register_insights(s,insight)[0];r=s.get('idea_candidate',key)
    for field in ('expected_benefit','differences','comparison','reject_if'):assert r['decision_context'][field]==idea[field]
    assert r['decision_context']['original_idea']==idea
    assert r['insight_ref']['output_sha256']==signature(insight['output'])
    # Draft remains unindexed: readability never bypasses the existing review gate.
    assert not s.all('knowledge_binding')
    d=next(n['document'] for n in graph(s,'project')['nodes'] if n['id']==key)
    assert not d['missing_fields']
    bind_knowledge(s,'project','idea_candidate',key)
    hits=search_memory(s,'project','abstention')
    assert hits and idea['reject_if'] in hits[0]['text'] and idea['differences'] in hits[0]['text']
    assert not any(w in markdown(d) for w in ('Bike','RMSLE','画像'))


def test_insight_change_invalidates_candidate_document_and_retrieval(tmp_path):
    s,insight,idea=seed(tmp_path);key=register_insights(s,insight)[0]
    bind_knowledge(s,'project','idea_candidate',key)
    insight['output']['ideas'][0]['reject_if']='Changed';s.put('research_insight',insight)
    d=document(s,'idea_candidate',key)
    assert d['status']=='needs_recheck' and not d['sections']
    assert not search_memory(s,'project','abstention')


def test_paper_evidence_keeps_context_not_just_quote(tmp_path):
    s,_,_=seed(tmp_path);d=document(s,'evidence','E')
    assert 'representative held-out' in markdown(d)
    assert d['references'][0]['page']==4
    assert d['sections'][0]['basis']=='source_statement'


def test_evidence_document_has_a_readable_title_not_a_raw_id(tmp_path):
    """Every other branch here either carries its own 'title' field or sets one explicitly;
    evidence records have neither, so without this the exported graph node falls back to
    its raw id (e.g. 'E-046688d0843b-00200') as its displayed title."""
    s,_,_=seed(tmp_path)
    d=document(s,'evidence','E')
    assert d['title']=='논문 발췌 · 4쪽'


def test_attempt_document_has_a_readable_title_not_a_raw_id(tmp_path):
    s,insight,idea=seed(tmp_path);key=register_insights(s,insight)[0]
    s.put('experiment_memory',dict(id='M1',project_id='project',status='recorded',observation='obs',metrics={},conditions={}))
    attempt=record_attempt(s,candidate_id=key,attempt_key='run-1',outcome='inconclusive',
                            source=dict(kind='experiment_memory',id='M1'),conditions='same')
    d=document(s,'idea_attempt',attempt['id'])
    assert d['title']=='실험 결과 · '+attempt['id']


def test_editorial_is_separate_exact_and_stales_with_original_source(tmp_path):
    s,insight,_=seed(tmp_path);key=register_insights(s,insight)[0];original=deepcopy(s.get('idea_candidate',key))
    kwargs=dict(kind='idea_candidate',record_id=key,title='근거 없는 답을 줄이기 위한 후보',summary='답변 수와 정확도의 절충을 비교',author='reviewer',
                sections=[dict(label='작동 원리',text='신뢰도가 낮은 답을 보류한다.',basis='source_statement')],
                citations=[dict(evidence_id='E',quote='Calibrated confidence can guide selective abstention.')])
    a=add_editorial(s,**kwargs);assert add_editorial(s,**kwargs)==a
    assert s.get('idea_candidate',key)==original
    d=document(s,'idea_candidate',key)
    assert d['editorial_author']=='reviewer' and d['record_sections'] and d['original_record']==original
    kwargs['citations'][0]['quote']='Invented passage'
    with pytest.raises(ValueError,match='Exact'):add_editorial(s,**kwargs)
    e=s.get('evidence','E');e['text']='Corrected source';s.put('evidence',e)
    d=document(s,'idea_candidate',key)
    assert d['editorial_status']=='needs_recheck' and d['status']=='needs_recheck'


def test_legacy_candidate_exposes_missing_fields_without_rewriting_history(tmp_path):
    s,_,_=seed(tmp_path)
    r=register_candidate(s,project_id='project',key='old',title='old',proposed_change='threshold',mechanism='calibration',
      conditions='held-out',target_element='answer_filter',motivation='paper',sources=[dict(kind='evidence',id='E',role='primary',reason='calibration')])
    d=document(s,'idea_candidate',r['id'])
    assert d['status']=='partial_record' and 'comparison' in d['missing_fields']
    assert s.get('idea_candidate',r['id'])==r


def test_editorial_cannot_promote_paper_or_not_run_into_measurement(tmp_path):
    s,_,_=seed(tmp_path)
    kwargs=dict(title='결과',summary='해석',author='reviewer',sections=[dict(label='관찰',text='개선됨',basis='reported_observation')])
    with pytest.raises(ValueError,match='not a reported observation'):
        add_editorial(s,kind='evidence',record_id='E',**kwargs)
    s.put('experiment_plan_outcome',dict(id='O',project_id='project',status='not_run'))
    with pytest.raises(ValueError,match='unexecuted'):
        add_editorial(s,kind='experiment_plan_outcome',record_id='O',**kwargs)


def test_attempt_measurements_are_source_derived_and_next_candidate_is_real(tmp_path):
    from research_knowledge.experiment_explanation import record_observation
    s,insight,_=seed(tmp_path);key=register_insights(s,insight)[0]
    m=record_observation(s,project_id='project',key='result',observation='Precision improved',metrics={'base':.8,'candidate':.9},
      conditions={'queries':'same frozen set'},verification='caller_reported',provenance='fixture',
      explanation=dict(question='Precision?',change='threshold',baseline='old',candidate='new',conditions='same queries',
       interpretation='Precision rose; cause not independently proven',next_action='Check coverage',limitations=['No future guarantee'],
       comparisons=[dict(label='precision',metric='precision',direction='max',baseline_ref='/metrics/base',candidate_ref='/metrics/candidate')]))
    a=record_attempt(s,candidate_id=key,attempt_key='run',outcome='improved',source={'kind':'experiment_memory','id':m['id']},conditions='same queries')
    d=document(s,'idea_attempt',a['id'])
    assert d['comparisons'][0]['gain']==pytest.approx(.1)
    assert d['comparisons'][0]['direction']=='max'
    m['metrics']['candidate']=.5;s.put('experiment_memory',m)
    d=document(s,'idea_attempt',a['id']);assert d['status']=='needs_recheck' and not d['comparisons']
