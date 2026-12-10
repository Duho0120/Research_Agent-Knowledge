from copy import deepcopy

import pytest

from research_knowledge.store import Store
from research_knowledge.experiment_explanation import (
    attach_explanation, describe, markdown, record_observation,
)


def fixture(tmp_path):
    store = Store(tmp_path)
    source = dict(id='OBS1', status='recorded', project_id='image-experiment',
                  observation='An old abbreviated observation', metrics={'old': .7, 'new': .8})
    store.put('experiment_memory', source)
    explanation = dict(
        question='Can augmentation improve image classification?',
        change='Add augmentation while holding the model fixed.',
        baseline='The existing image classifier.', candidate='The same classifier with augmentation.',
        conditions='The same image validation set and seed.',
        interpretation='This comparison concerns the supplied validation set.',
        next_action='Check the experiment criterion before adoption.',
        limitations=['One fixed validation set.'], terms={'accuracy': 'Fraction of correct predictions.'},
        comparisons=[dict(label='Same validation images', metric='accuracy', direction='max',
                          baseline_ref='/metrics/old', candidate_ref='/metrics/new')])
    return store, source, explanation


def test_numbers_and_direction_come_from_source_and_render_across_domains(tmp_path):
    store, source, explanation = fixture(tmp_path)
    attached = attach_explanation(store, source_kind='experiment_memory', source_id=source['id'], explanation=explanation, author='test')
    assert attach_explanation(store, source_kind='experiment_memory', source_id=source['id'], explanation=explanation, author='test') == attached
    description = describe(store, 'experiment_memory', source['id'])
    row = description['comparisons'][0]
    assert row['baseline'] == .7 and row['candidate'] == .8 and row['result'] == '개선'
    assert '높을수록 좋음' in markdown(description)
    assert len(description['sections']) == 8
    assert store.get('experiment_memory', source['id']) == source


def test_missing_measurement_reference_cannot_be_fabricated(tmp_path):
    store, source, explanation = fixture(tmp_path)
    explanation['comparisons'][0]['candidate_ref'] = '/metrics/not_measured'
    with pytest.raises(ValueError, match='does not exist'):
        attach_explanation(store, source_kind='experiment_memory', source_id=source['id'], explanation=explanation, author='test')
    assert not store.all('record_explanation')


def test_stale_explanation_and_sparse_old_record_do_not_invent_comparison(tmp_path):
    store, source, explanation = fixture(tmp_path)
    empty = describe(store, 'experiment_memory', source['id'])
    assert empty['status'] == 'needs_explanation' and not empty['comparisons']
    attach_explanation(store, source_kind='experiment_memory', source_id=source['id'], explanation=explanation, author='test')
    source['metrics']['new'] = .6
    store.put('experiment_memory', source)
    stale = describe(store, 'experiment_memory', source['id'])
    assert stale['status'] == 'needs_recheck' and not stale['comparisons']


def test_normal_observation_entry_requires_explanation_and_is_immutable(tmp_path):
    store, source, explanation = fixture(tmp_path)
    args = dict(project_id='image-experiment', key='run1', observation='Observed validation comparison',
                metrics=source['metrics'], conditions={'split': 'fixed'}, verification='measured',
                provenance='local://run1', explanation=explanation)
    first = record_observation(store, **args)
    assert record_observation(store, **args) == first
    assert describe(store, 'experiment_memory', first['id'])['status'] == 'source_bound_explanation'
    args['explanation'] = deepcopy(explanation)
    args['explanation']['limitations'] = []
    with pytest.raises(ValueError, match='limitations'):
        record_observation(store, **args)
    args['explanation'] = explanation
    args['metrics'] = {'old': .8, 'new': .9}
    with pytest.raises(ValueError, match='different measurements'):
        record_observation(store, **args)


def test_gain_only_record_does_not_invent_absolute_scores(tmp_path):
    store, source, explanation = fixture(tmp_path)
    source['metrics'] = {'gain': -.01}
    store.put('experiment_memory', source)
    explanation['comparisons'] = [dict(label='Compared candidate', metric='latency', direction='min', mode='gain', gain_ref='/metrics/gain')]
    attach_explanation(store, source_kind='experiment_memory', source_id=source['id'], explanation=explanation, author='test')
    row = describe(store, 'experiment_memory', source['id'])['comparisons'][0]
    assert row['baseline'] is None and row['candidate'] is None and row['result'] == '악화'


def test_normal_plan_outcome_builds_contextual_description(store,seeded):
    from test_plan_memory import draft
    from research_knowledge.plan_memory import record_outcome,outcome_markdown
    plan,packet,evidence=draft(store,seeded)
    result=record_outcome(store,plan['id'],status='user_reported_completed',
                          note='Observed one reported metric, comparison pending',
                          metrics={'custom_metric':.4},conditions={'split':'fixed'},
                          provenance='local://reported')
    description=describe(store,'experiment_plan_outcome',result['id'])
    assert description['status']=='source_bound_explanation'
    assert description['measurements'][0]['value']==.4
    assert not description['comparisons']
    assert '무엇을 알아보려 했나' in outcome_markdown(store,result['id'])
