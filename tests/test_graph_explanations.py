import pytest
from research_knowledge.store import Store
from research_knowledge.graph_explanations import save_concept,bind_concepts,save_comparison,comparison_views
from research_knowledge.knowledge_documents import document,markdown

def seeded(tmp_path):
    s=Store(tmp_path)
    s.put('experiment_memory',dict(id='M',project_id='p',status='recorded',observation='same frozen set',metrics={'a':.8,'b':.7}))
    s.put('experiment_plan_outcome',dict(id='O',project_id='p',status='not_run'))
    return s

def test_concept_is_shared_stored_explanation_with_toy_example_and_stale_guard(tmp_path):
    s=seeded(tmp_path)
    args=dict(project_id='p',key='importance',name='학습 가중치',summary='학습 사례의 중요도를 조절',mechanism='오차 반영 정도를 바꿈',
       procedure=['중요도 지정','학습에 전달'],example='두 사례에 1과 2의 중요도 부여',limitations='중요도가 높아져도 항상 성능이 오르지는 않음',
       sources=[{'kind':'experiment_memory','id':'M'}],author='researcher')
    c=save_concept(s,**args);assert save_concept(s,**args)==c
    bind_concepts(s,project_id='p',source_kind='experiment_memory',source_id='M',concept_ids=[c['id']])
    d=document(s,'experiment_memory','M');assert d['concepts'][0]['example_is_illustrative']
    assert '이해용 예시 · 실측 아님' in markdown(d)
    m=s.get('experiment_memory','M');m['metrics']['a']=.5;s.put('experiment_memory',m)
    assert not document(s,'experiment_memory','M')['concepts']

def group(s,direction='min'):
    return save_comparison(s,project_id='p',key='compare',title='고정 비교',metric='error',direction=direction,
       conditions={'split':'same frozen test'},source_kind='experiment_memory',source_id='M',
       entries=[{'kind':'baseline','id':'A','label':'A','value_ref':'/metrics/a'},
                {'kind':'baseline','id':'B','label':'B','value_ref':'/metrics/b'}],author='researcher')

def test_best_respects_metric_direction_and_never_reuses_stale_values(tmp_path):
    s=seeded(tmp_path);group(s)
    assert comparison_views(s,'p')[0]['best_ids']==['B']
    group(s,'max');assert comparison_views(s,'p')[0]['best_ids']==['A']
    assert not comparison_views(s,'other')
    m=s.get('experiment_memory','M');m['metrics']['a']=.6;s.put('experiment_memory',m)
    assert not comparison_views(s,'p')[0]['best_ids']
    group(s,'max');assert comparison_views(s,'p')[0]['best_ids']==['B']

def test_not_run_and_invented_metric_are_not_rankable(tmp_path):
    s=seeded(tmp_path)
    with pytest.raises(ValueError,match='unexecuted'):
        save_comparison(s,project_id='p',key='x',title='x',metric='x',direction='min',conditions={'split':'fixed'},source_kind='experiment_plan_outcome',source_id='O',entries=[],author='a')
    # Removing a measurement from the actual stored record invalidates the pointer.
    m=s.get('experiment_memory','M');m['metrics'].pop('a');s.put('experiment_memory',m)
    with pytest.raises(ValueError,match='does not exist'):group(s)

def test_equal_values_mark_a_tie(tmp_path):
    s=seeded(tmp_path);m=s.get('experiment_memory','M');m['metrics']['a']=.7;s.put('experiment_memory',m);group(s)
    assert comparison_views(s,'p')[0]['best_ids']==['A','B']
