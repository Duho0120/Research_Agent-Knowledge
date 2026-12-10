from copy import deepcopy

import pytest

from research_knowledge.store import Store
from research_knowledge.candidate_lineage import register_candidate, record_attempt, register_insights, graph


def seeded(tmp_path):
    store = Store(tmp_path)
    store.put('evidence', dict(id='E1', paper_id='P1', text='Exact split trees differ from binned trees.'))
    store.put('experiment_memory', dict(id='M1', project_id='project', status='recorded',
              observation='Candidate improved only under some weights', metrics={'gain': .01}, conditions={'weights': 'tail'}))
    base = dict(project_id='project', key='first', title='Compare learners',
                proposed_change='Use exact split learner', mechanism='Different partition boundaries',
                conditions='Same inputs and split', target_element='predictor', motivation='paper',
                sources=[dict(kind='evidence', id='E1', role='primary', reason='Different tree splits')])
    return store, base


def test_retry_keeps_candidate_and_color(tmp_path):
    store, spec = seeded(tmp_path)
    first = register_candidate(store, **spec)
    attempt = dict(candidate_id=first['id'], attempt_key='run-1', outcome='inconclusive',
                   source=dict(kind='experiment_memory', id='M1'), conditions='tail weighting')
    result = record_attempt(store, **attempt)
    assert record_attempt(store, **attempt) == result
    assert register_candidate(store, **spec) == first
    assert graph(store, 'project')['nodes'][-1]['candidate_id'] == first['id']
    node = next(n for n in graph(store, 'project')['nodes'] if n['id'] == first['id'])
    assert node['color'] == 'purple'
    attempt['outcome'] = 'improved'
    with pytest.raises(ValueError, match='immutable'):
        record_attempt(store, **attempt)


def test_observation_derived_child_preserves_paper_ancestor(tmp_path):
    store, spec = seeded(tmp_path)
    parent = register_candidate(store, **spec)
    spec.update(key='child', title='Adjust observed failure', proposed_change='Change one feature',
                motivation='experiment', parents=[parent['id']], change_reason='Observed segment error',
                sources=[dict(kind='experiment_memory', id='M1', role='primary', reason='Observed conditional gain')])
    child = register_candidate(store, **spec)
    data = graph(store, 'project')
    assert next(n for n in data['nodes'] if n['id'] == child['id'])['color'] == 'yellow'
    assert any(e['source'] == parent['id'] and e['target'] == child['id'] and e['relation'] == 'derived_from' for e in data['edges'])
    assert not graph(store, 'other')['nodes']


def test_mixed_requires_both_primary_sources_and_stale_sources_are_marked(tmp_path):
    store, spec = seeded(tmp_path)
    spec['motivation'] = 'mixed'
    with pytest.raises(ValueError, match='primary'):
        register_candidate(store, **spec)
    spec['sources'].append(dict(kind='experiment_memory', id='M1', role='primary', reason='Measured limitations'))
    candidate = register_candidate(store, **spec)
    store.put('evidence', dict(id='E1', paper_id='P1', text='New text', superseded=True))
    node = next(n for n in graph(store, 'project')['nodes'] if n['id'] == candidate['id'])
    assert node['color'] == 'yellow_purple' and not node['source_current']


def test_rejected_review_verdict_and_reason_are_carried_to_the_graph_node(tmp_path):
    """A candidate is immutable once registered regardless of review outcome, so the graph's
    own review_status/review_reason lookup is the only place a 'reject' verdict is visible -
    without it, a declined idea looks identical to an adopted one in the exported graph."""
    store, spec = seeded(tmp_path)
    store.put('research_insight', dict(id='RI-test1', status='reviewed_insights',
        review_output={'idea_reviews': [{'idea_id': 'idea1', 'verdict': 'reject',
                                          'reason': 'Missing adjacency matrix detail'}]}))
    spec.update(key='RI-test1:idea1')
    candidate = register_candidate(store, **spec)
    node = next(n for n in graph(store, 'project')['nodes'] if n['id'] == candidate['id'])
    assert node['review_status'] == 'reject'
    assert node['review_reason'] == 'Missing adjacency matrix detail'


def _insight_with_method(store, method):
    store.put('evidence', dict(id='E-'+method, paper_id='P-'+method, text='A relevant passage.'))
    store.put('axis_scope', dict(id='AX-'+method, spec={'current_axis': {'id': method}}))
    idea = dict(id='idea-1', title='t', proposed_change='c', mechanism='m', transfer_conditions='cond',
                expected_benefit='b', differences='d', comparison='comp', reject_if='r',
                paper_basis=[dict(evidence_id='E-'+method, quote='A relevant passage.', paper_statement='s')])
    insight = dict(id='RI-'+method, project_id='project', context={'question': 'q', 'axis_scope_id': 'AX-'+method},
                   output={'ideas': [idea]})
    store.put('research_insight', insight)
    return insight


@pytest.mark.parametrize('method,expected', [
    ('model_architecture', 'model_definition'), ('feature_engineering', 'feature_representation'),
    ('data_loading', 'data_load'), ('training_procedure', 'training_procedure'), ('loss_objective', 'loss_objective'),
    ('research_strategy', 'unspecified'), ('some_unmapped_method', 'unspecified'),
])
def test_paper_method_maps_to_the_matching_pipeline_stage_target_element(tmp_path, method, expected):
    """Research_Agent's _pipeline_mesh only connects a candidate to its pipeline-stage node
    when target_element names one of that mesh's specific slots; a declared paper-search
    method that clearly names one of those slots should translate to it instead of leaving
    every paper-derived candidate permanently unconnected from the pipeline graph."""
    store = Store(tmp_path)
    insight = _insight_with_method(store, method)
    key = register_insights(store, insight)[0]
    assert store.get('idea_candidate', key)['target_element'] == expected


def test_missing_axis_scope_falls_back_to_unspecified(tmp_path):
    store = Store(tmp_path)
    insight = _insight_with_method(store, 'model_architecture')
    insight['context']['axis_scope_id'] = 'AX-does-not-exist'
    key = register_insights(store, insight)[0]
    assert store.get('idea_candidate', key)['target_element'] == 'unspecified'


def test_reading_location_and_unexecuted_plans_cannot_determine_origin(tmp_path):
    store, spec = seeded(tmp_path)
    spec['sources'] = [dict(kind='wiki_head', id='W1', role='primary', reason='Read a wiki')]
    with pytest.raises(ValueError, match='original'):
        register_candidate(store, **spec)
    store.put('experiment_plan_outcome', dict(id='O1', project_id='project', status='not_run'))
    spec.update(motivation='experiment', sources=[dict(kind='experiment_plan_outcome', id='O1', role='primary', reason='Not executed')])
    with pytest.raises(ValueError, match='unexecuted'):
        register_candidate(store, **spec)


def test_reported_completion_attaches_to_original_candidate_without_claiming_gain(tmp_path):
    from research_knowledge.experiment_plans import seal
    from research_knowledge.candidate_lineage import link_plan, attach_reported_outcome
    store, spec = seeded(tmp_path)
    candidate = register_candidate(store, **spec)
    plan = seal(store, 'experiment_plan', dict(id='PLAN1', project_id='project'))
    link_plan(store, candidate['id'], plan['id'])
    outcome = dict(id='OUT1', project_id='project', plan_id=plan['id'],
                   plan_sha256=plan['record_sha256'], status='user_reported_completed',
                   conditions={'split': 'time'}, metrics={'RMSLE': .3})
    store.put('experiment_plan_outcome', outcome)
    attach_reported_outcome(store, outcome)
    attach_reported_outcome(store, outcome)
    assert len(store.all('idea_attempt')) == 1
    assert store.all('idea_attempt')[0]['outcome'] == 'inconclusive'
    assert store.all('idea_candidate')[0]['motivation'] == 'paper'
