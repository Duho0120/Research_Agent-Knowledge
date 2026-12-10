"""Evidence-linked idea families and bounded trials; never executes experiments."""
from copy import deepcopy
from math import isfinite
from decimal import Decimal
import json
import re
from pathlib import Path
from .store import uid, now, dump, digest
from .insights import signature, require_text
from .experiment_plans import record

KIND = 'literature_exploration'
TERMINAL = {'rejected', 'archived', 'improvement_candidate', 'stopped'}


def number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        raise ValueError('Finite numeric measurements required')
    return value


def _threshold(row, key):
    if number(row[key]) < 0:
        raise ValueError('Thresholds cannot be negative')


def validate_policy(policy):
    require_text(policy, ('rationale',))
    primary = policy['primary']
    for row in [primary] + policy['guardrails'] + policy['promising_signals']:
        require_text(row, ('metric', 'unit', 'reference_provenance'))
        if row['direction'] not in {'min', 'max'}:
            raise ValueError('Explicit min/max metric direction required')
        number(row['reference'])
    for key in ('min_gain', 'reject_regression', 'promising_regression'):
        _threshold(primary, key)
    if primary['min_gain'] <= 0 or primary['promising_regression'] > primary['reject_regression']:
        raise ValueError('Positive gain and promising tolerance inside rejection tolerance required')
    for row in policy['guardrails']:
        _threshold(row, 'max_regression')
    for row in policy['promising_signals']:
        _threshold(row, 'min_gain')
        if row['min_gain'] <= 0:
            raise ValueError('Promising signal must require a positive gain')
    rows = [primary] + policy['guardrails'] + policy['promising_signals']
    if len({r['metric'] for r in rows}) != len(rows):
        raise ValueError('Distinct declared metric names required')


def checked_synthesis(store, key, idea_id):
    from .synthesis import check_corpus, source_payload, validate_synthesis, cited
    from .source_policy import eligibility
    r = store.get('paper_synthesis', key)
    if r['status'] != 'reviewed_synthesis' or signature(r['output']) != r['output_sha256']:
        raise ValueError('Unchanged independently reviewed synthesis required')
    c = check_corpus(store, r['corpus_id'])
    if c['manifest_sha256'] != r['manifest_sha256']:
        raise ValueError('Synthesis sources changed')
    sources = source_payload(store, c)
    validate_synthesis(r['output'], c, sources)
    if r.get('revision_id'):
        from .synthesis_revisions import check_revision
        packet, base, original_corpus = check_revision(store, r['revision_id'])
        if packet['record_sha256'] != r['revision_sha256'] or packet['output'] != r['output']:
            raise ValueError('Researcher revision differs from reviewed packet')
        checks = [(r['review_task_id'], r['review_output'])]
    else:
        checks = [(r['generation_task_id'], r['output']), (r['review_task_id'], r['review_output'])]
    for task_id, output in checks:
        t = store.get('task', task_id)
        if t['status'] != 'completed' or t.get('output') != output:
            raise ValueError('Synthesis or independent review task changed')
    matches = [x for x in r['output']['ideas'] if x['id'] == idea_id]
    reviews = [x for x in r['review_output']['idea_reviews'] if x['idea_id'] == idea_id]
    if len(matches) != 1 or len(reviews) != 1 or reviews[0]['verdict'] != 'keep':
        raise ValueError('A kept source-linked idea is required; no forced application')
    idea = matches[0]
    if not any(x['role'] == 'method' for x in idea['contributions']):
        raise ValueError('Applicability cautions alone are not a paper-derived experiment method')
    ids = sorted({x['paper_id'] for x in idea['paper_basis']})
    lookup = {e['id']: e for p in sources for e in p['evidence']}
    for cite in reviews[0]['citations']:
        cited(cite, lookup)
    if not set(ids).issubset({x['paper_id'] for x in reviews[0]['citations']}):
        raise ValueError('Review must cover all contributing papers')
    gates = [eligibility(store, pid) for pid in ids]
    if not all(x['eligible'] for x in gates):
        raise ValueError('Only identity-checked academic papers may support exploration')
    return r, c, idea, gates


def source_current(store, family):
    r, c, idea, gates = checked_synthesis(store, family['synthesis_id'], family['idea_id'])
    if signature(r) != family['synthesis_sha256'] or gates != family['source_gates']:
        raise ValueError('Paper understanding or source identity changed; recheck before another trial')
    if family.get('application_policy_version',1)>=2:
        from .application_readiness import gate
        ready=gate(store,family['readiness_id'],stage=family['exploration_stage'],project_id=family['project_id'],
                   conditions=family['conditions'],experiment_mode=family['experiment_mode'])
        if ready['record_sha256']!=family['readiness_sha256']:raise ValueError('Application readiness changed')
    if family.get('axis_policy_version'):
        from . import axis_scope as ax
        axis=ax.checked(store,family['axis_scope_id'],project_id=family['project_id'],baseline_revision=family['conditions']['baseline_revision'])
        if axis['record_sha256']!=family['axis_scope_sha256']:raise ValueError('Experiment axis changed')
    return r, c, idea


def _seal(row):
    row = deepcopy(row)
    row.pop('record_sha256', None)
    row['record_sha256'] = signature(row)
    return row


def _commit(store, before, after):
    """Compare-and-swap prevents concurrent trial/result writes from losing history."""
    after = _seal(after)
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        raw = db.execute('SELECT payload FROM records WHERE kind=? AND id=?', (KIND, before['id'])).fetchone()
        if raw is None or json.loads(raw[0]) != before:
            raise ValueError('Exploration changed concurrently; reload before writing')
        store.put_in(db, KIND, after)
    from .round_memory import bind_knowledge, index_project
    bind_knowledge(store, after['project_id'], KIND, after['id'])
    index_project(store, after['project_id'])
    return after


def create_family(store, *, synthesis_id, idea_id, family_key, policy, conditions, trial_value, experiment_mode=None, readiness_id=None, exploration_stage="application", axis_scope_id=None):
    """Freeze an idea, comparison identity and thresholds before seeing any result."""
    r, c, idea, gates = checked_synthesis(store, synthesis_id, idea_id)
    require_text({'family_key': family_key}, ('family_key',))
    validate_policy(policy)
    require_text(conditions, ('data_revision', 'evaluation_revision', 'baseline_revision', 'fixed_protocol'))
    require_text(trial_value, ('problem_connection', 'information_gain', 'prior_attempts', 'cost_and_feasibility', 'risk_and_stop'))
    from .application_readiness import gate
    if not readiness_id:raise ValueError('Explicit source/local application-readiness assessment required')
    readiness=gate(store,readiness_id,stage=exploration_stage,project_id=c['project_id'],conditions=conditions,experiment_mode=experiment_mode)
    if experiment_mode is None:raise ValueError('Explicit experiment mode required')
    corpus_papers={p['paper_id'] for p in c['packets']}
    if any(store.get('evidence',eid)['paper_id'] not in corpus_papers for eid in readiness['evidence_revisions']):
        raise ValueError('Readiness cites a paper outside the reviewed corpus')
    from . import axis_scope as ax
    if not axis_scope_id:raise ValueError('Explicit current-axis scope required for a new experiment family')
    axis=ax.checked(store,axis_scope_id,project_id=c['project_id'],experiment_id=c['experiment_id'],baseline_revision=conditions['baseline_revision'])
    if c['context'].get('axis_scope_id') and c['context']['axis_scope_id']!=axis_scope_id:
        raise ValueError('Idea corpus and application use different axis scopes')
    if axis['spec']['search_mode']!='support_current_axis':raise ValueError('Axis-review reading cannot become an application family')
    # This is a declared review input, never a substitute for independent LLM or user review.
    normalized = re.sub(r'\s+', ' ', family_key.casefold()).strip()
    row = _seal({'id': uid('LE'), 'created_at': now(), 'project_id': c['project_id'], 'round_id': c['round_id'],
        'question': c['context']['question'], 'synthesis_id': synthesis_id, 'idea_id': idea_id,
        'synthesis_sha256': signature(r), 'source_gates': gates, 'idea': deepcopy(idea),
        'family_key': normalized, 'policy': deepcopy(policy), 'conditions': deepcopy(conditions),
        'axis_policy_version':ax.VERSION,'axis_scope_id':axis_scope_id,'axis_scope_sha256':axis['record_sha256'],'axis_scope':axis,
        'application_policy_version':2,'experiment_mode':experiment_mode,'exploration_stage':exploration_stage,
        'readiness_id':readiness_id,'readiness_sha256':readiness['record_sha256'],
        'application_readiness':deepcopy(readiness),
        'trial_value': deepcopy(trial_value), 'trial_value_verification': 'declared_for_review_not_independently_judged',
        'max_attempts': 4, 'attempts': [], 'status': 'ready_for_first_proposal', 'lessons': None,
        'execution_authority': False, 'original_integration_permitted': False})
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        rows = db.execute('SELECT payload FROM records WHERE kind=?', (KIND,)).fetchall()
        if any(x['project_id'] == row['project_id'] and x['family_key'] == normalized for x in (json.loads(v[0]) for v in rows)):
            raise ValueError('Existing idea family must be reused; renaming a paper cannot reset its attempt budget')
        store.put_in(db, KIND, row)
    from .round_memory import bind_knowledge, index_project
    bind_knowledge(store, row['project_id'], KIND, row['id'])
    index_project(store, row['project_id'])
    return row


def propose_attempt(store, key, *, change, hypothesis, reason, prior_attempt_id=None, diagnostic=None, change_spec=None):
    before = record(store, KIND, key)
    if before.get('application_policy_version',1)<2:
        raise ValueError('Legacy family is history-only; prepare a new readiness-reviewed diagnostic instead of resetting attempts')
    from . import axis_scope as ax
    if before.get('axis_policy_version')!=ax.VERSION:raise ValueError('Legacy family needs a fresh axis-bound plan; preserve its history')
    source_current(store, before)
    scope=ax.checked(store,before['axis_scope_id'])
    scoped_change=ax.validate_change(scope,change_spec)
    if before['status'] not in {'ready_for_first_proposal', 'followup_available'} or len(before['attempts']) >= 4:
        raise ValueError('No next attempt available; at most first plus three additional attempts')
    require_text({'change': change, 'hypothesis': hypothesis, 'reason': reason}, ('change', 'hypothesis', 'reason'))
    last = before['attempts'][-1] if before['attempts'] else None
    if last:
        if prior_attempt_id != last['id']:
            raise ValueError('Follow-up must refer to the immediately preceding result')
        require_text(diagnostic or {}, ('observation', 'cause_hypothesis', 'why_this_change', 'falsifier'))
        known = dump(last['result'])
        quote = diagnostic['observation']
        if quote not in known:
            raise ValueError('Follow-up observation must quote the stored preceding result')
        if any(x['change'].strip().casefold() == change.strip().casefold() for x in before['attempts']):
            raise ValueError('Identical change is not an informative follow-up')
    elif prior_attempt_id is not None:
        raise ValueError('First attempt cannot refer to invented history')
    after = deepcopy(before)
    attempt = {'id': uid('LET'), 'ordinal': len(after['attempts']) + 1, 'created_at': now(),
        'change': change, 'hypothesis': hypothesis, 'reason': reason,'change_spec':deepcopy(change_spec),'scoped_change':scoped_change,
        'prior_attempt_id': prior_attempt_id, 'diagnostic': deepcopy(diagnostic),
        'review': None, 'result': None, 'status': 'pending_user_review', 'execution_authority': False}
    after['attempts'].append(attempt)
    after['status'] = 'pending_user_review'
    return _commit(store, before, after)


def review_attempt(store, key, *, attempt_id, decision, note):
    """Trusted user decision on a concrete change; does not launch anything."""
    before = record(store, KIND, key)
    source_current(store, before)
    require_text({'note': note}, ('note',))
    if decision not in {'approve', 'reject'} or before['status'] != 'pending_user_review':
        raise ValueError('Pending proposal and explicit approve/reject required')
    after = deepcopy(before)
    a = after['attempts'][-1]
    if a['id'] != attempt_id:
        raise ValueError('Review must identify the current exact attempt')
    a['review'] = {'actor': 'trusted_user', 'decision': decision, 'note': note, 'created_at': now(),
        'scope': 'Accept a recorded isolated trial proposal; no runtime execution or external-call permission'}
    a['status'] = 'awaiting_reported_result' if decision == 'approve' else 'user_rejected'
    after['status'] = a['status'] if decision == 'approve' else 'stopped'
    return _commit(store, before, after)


def evaluate(policy, metrics, *, implementation_valid):
    validate_policy(policy)
    if not isinstance(implementation_valid, bool):
        raise ValueError('Explicit implementation validity required')
    rows = [policy['primary']] + policy['guardrails'] + policy['promising_signals']
    if not isinstance(metrics, dict) or set(metrics) != {r['metric'] for r in rows}:
        raise ValueError('Supply exactly the preregistered metrics, including guardrails and signals')
    gains = {r['metric']: (Decimal(str(number(metrics[r['metric']]))) - Decimal(str(r['reference']))) * (1 if r['direction'] == 'max' else -1) for r in rows}
    p = policy['primary']
    primary_gain = gains[p['metric']]
    failed = [r['metric'] for r in policy['guardrails'] if gains[r['metric']] < -Decimal(str(r['max_regression']))]
    signals = [r['metric'] for r in policy['promising_signals'] if gains[r['metric']] >= Decimal(str(r['min_gain']))]
    near_best = primary_gain >= -Decimal(str(p['promising_regression']))
    if not implementation_valid:
        decision, reason = 'inconclusive', 'Implementation invalid: measurements cannot establish the idea effect'
    elif failed or primary_gain < -Decimal(str(p['reject_regression'])):
        decision, reason = 'rejected', 'Predeclared regression or guardrail violated'
    elif primary_gain >= Decimal(str(p['min_gain'])):
        decision, reason = 'improvement_candidate', 'Primary gain and guardrails pass; replication/adoption review still required'
    elif near_best or signals:
        decision, reason = 'promising', 'Below improvement threshold, but predeclared near-best or useful signal passes'
    else:
        decision, reason = 'no_signal', 'No predeclared promising signal; no automatic extra trials'
    return {'decision': decision, 'reason': reason, 'gains': {k:float(v) for k,v in gains.items()}, 'failed_guardrails': failed,
        'promising_signals': signals, 'near_best': near_best, 'statistical_significance_established': False}


def record_result(store, key, *, attempt_id, metrics, conditions, implementation_valid, provenance,
                  observations, limitations, data_nature, usage_ids, artifact_paths, combination_measurements=None):
    before = record(store, KIND, key)
    require_text({'provenance': provenance}, ('provenance',))
    if data_nature not in {'synthetic_test', 'reported_real_experiment'}:
        raise ValueError('Explicit synthetic or reported-real origin required')
    for values in (observations, limitations, usage_ids, artifact_paths):
        if not isinstance(values, list) or any(not isinstance(x, str) or not x.strip() for x in values):
            raise ValueError('Explicit string lists required')
    if not observations or not limitations or (data_nature == 'reported_real_experiment' and not artifact_paths):
        raise ValueError('Observations, limitations and real-result artifacts required')
    if conditions != before['conditions']:
        raise ValueError('Different data, baseline or evaluation cannot be counted as the same controlled comparison')
    if before['status'] != 'awaiting_reported_result' or before['attempts'][-1]['id'] != attempt_id:
        raise ValueError('Only the reviewed pending attempt can receive one result')
    # Results are preserved even if paper evidence becomes stale after starting a trial.
    decision = evaluate(before['policy'], metrics, implementation_valid=implementation_valid)
    combination=None
    if before.get('experiment_mode')=='component_combination' and before.get('exploration_stage')=='application':
        from .application_readiness import assess_combination
        if not isinstance(combination_measurements,dict):raise ValueError('Standalone component measurements required for a combination outcome')
        combination=assess_combination(component_metrics=combination_measurements['component_metrics'],
            baseline_id=combination_measurements['baseline_id'],mixture_value=metrics[before['policy']['primary']['metric']],
            direction=before['policy']['primary']['direction'],min_gain=before['policy']['primary']['min_gain'],
            guardrails_passed=not decision['failed_guardrails'] and decision['decision']!='rejected' and implementation_valid)
    artifacts = []
    for value in artifact_paths:
        path = Path(value).resolve()
        if not path.is_file():
            raise ValueError('Result artifact does not exist')
        artifacts.append({'path': str(path), 'sha256': digest(path.read_bytes())})
    costs = []
    for value in usage_ids:
        u = store.get('usage', value)
        if u.get('experiment_id') != attempt_id:
            raise ValueError('Usage must explicitly belong to this attempt, not an unrelated call')
        costs.append({'usage_id': value, 'usage_sha256': signature(u), 'usage': u.get('usage'), 'cost': u.get('cost'),
                      'duration_seconds': u.get('duration_seconds')})
    after = deepcopy(before)
    a = after['attempts'][-1]
    a['status'] = 'reported'
    a['result'] = {'metrics': deepcopy(metrics), 'conditions': deepcopy(conditions),
        'implementation_valid': implementation_valid, 'provenance': provenance, 'observations': observations,
        'limitations': limitations, 'data_nature': data_nature, 'artifacts': artifacts, 'usage': costs,
        'usage_coverage': 'linked_records_only_not_total_cost' if costs else 'not_reported_not_zero',
        'verification': 'local_artifact_hash_and_declared_metrics_not_independent_execution_audit', 'evaluation': decision, 'combination_assessment':combination}
    if decision['decision'] == 'promising' and len(after['attempts']) < 4:
        after['status'] = 'followup_available'
    else:
        after['status'] = {'promising': 'archived', 'no_signal': 'archived', 'inconclusive': 'stopped'}.get(decision['decision'], decision['decision'])
    return _commit(store, before, after)


def conclude(store, key, *, observation, cause_hypothesis, unresolved, reactivation_conditions):
    before = record(store, KIND, key)
    if before['status'] not in TERMINAL | {'followup_available'}:
        raise ValueError('Conclude a finished decision or stop an optional follow-up early')
    require_text({'observation': observation, 'cause_hypothesis': cause_hypothesis}, ('observation', 'cause_hypothesis'))
    for values in (unresolved, reactivation_conditions):
        if not isinstance(values, list) or not values or any(not isinstance(x, str) or not x.strip() for x in values):
            raise ValueError('Explicit unresolved questions and conditions for revisiting required')
    if before['lessons'] is not None:
        raise ValueError('Conclusion already recorded; preserve the original interpretation')
    after = deepcopy(before)
    if after['status'] == 'followup_available':
        after['status'] = 'stopped'
    after['lessons'] = {'observation': observation, 'cause_hypothesis': cause_hypothesis,
        'cause_verification': 'hypothesis_not_established', 'unresolved': unresolved,
        'reactivation_conditions': reactivation_conditions, 'paper_globally_rejected': False}
    return _commit(store, before, after)


def view(store, key):
    r = record(store, KIND, key)
    try:
        source_current(store, r)
        current = True
    except (ValueError, KeyError):
        current = False
    return {'record': r, 'sources_current': current, 'remaining_attempts': max(0, 4-len(r['attempts'])),
        'next_action': 'recheck_sources' if not current else {
            'ready_for_first_proposal': 'prepare_isolated_trial_proposal',
            'followup_available': 'diagnose_then_propose_or_stop',
            'pending_user_review': 'request_user_review',
            'awaiting_reported_result': 'await_separately_executed_result',
            'improvement_candidate': 'replicate_and_review_before_adoption',
        }.get(r['status'], 'retain_for_future_retrieval'),
        'execution_authority': False, 'automated_executor_implemented': False}


def memory_projection(store, key):
    v = view(store, key)
    r = v['record']
    return {'question': r['question'], 'family_key': r['family_key'], 'idea': r['idea'],'axis_scope':r.get('axis_scope'),
        'status': r['status'], 'policy': r['policy'], 'conditions': r['conditions'], 'attempts': r['attempts'],
        'application_readiness':r.get('application_readiness'),'experiment_mode':r.get('experiment_mode','legacy_unspecified'),
        'lessons': r['lessons'], 'sources_current': v['sources_current'],
        'verification': 'reported_trial_history_not_paper_fact', 'execution_authority': False,
        'reuse_rule': 'Do not repeat unchanged failed conditions. Inspect causes as hypotheses; new evidence or changed conditions may justify a new reviewed comparison.'}


def search_brief(store, project_id, question, limit=5):
    """Question-scoped retrieval plus local history revision; no external research."""
    from .round_memory import search_memory
    hits = [c for c in search_memory(store, project_id, question, limit=50) if c['source_kind'] == KIND][:limit]
    revisions = sorted((r['id'], r['record_sha256']) for r in store.all(KIND) if r['project_id'] == project_id)
    return {'question': question, 'history_revision': signature(revisions), 'hits': hits,
        'method': 'question-scoped lexical FTS5; not semantic coverage guarantee', 'external_calls': 0,
        'rules': ['Reported results are not paper facts.', 'Find evidence for unresolved mechanisms, failure conditions or missing alternatives; avoid unchanged repetitions.',
                  'Do not globally exclude a paper because one implementation failed.', 'No hits does not prove that an idea has never been tried.']}


def query_history(store, project_id, question, *, max_bytes=16000):
    """Bounded derived history for the exact permission-bound search packet."""
    brief = search_brief(store, project_id, question)
    rows = []
    omitted = 0
    for card in brief['hits']:
        v = memory_projection(store, card['source_id'])
        row = {k:v[k] for k in ('question','family_key','status','conditions','lessons','sources_current')}
        row['source_id'] = card['source_id']
        row['attempts'] = [{'id':a['id'],'change':a['change'],
            'result':None if a['result'] is None else {k:a['result'][k] for k in ('metrics','evaluation','data_nature','implementation_valid')}} for a in v['attempts']]
        if len(rows) >= 3 or len(dump(rows+[row]).encode('utf-8')) > max_bytes:
            omitted += 1
            continue
        rows.append(row)
    return {'history_revision':brief['history_revision'],'selected_history':rows,'omitted_retrieved_records':omitted,
        'scope':'Derived experiment information, possibly private; included in the frozen permission scope. No raw data or code.',
        'coverage':'bounded lexical matches, not complete history','rules':brief['rules']}


def markdown(store, key):
    v = view(store, key)
    r = v['record']
    lines = [f"# 논문 아이디어 탐색: {r['idea']['title']}", '',
        f"상태: {r['status']} / 시도 {len(r['attempts'])}/4 / 출처 최신: {v['sources_current']}", '',
        f"질문: {r['question']}", '', f"출처: [[syntheses/{r['synthesis_id']}]] / 아이디어 {r['idea_id']}", '',
        '첫 시도 + 근거가 있는 후속 최대 3회입니다. 실험 자동 실행·기존 에이전트 연결은 없습니다.', '',
        '## 논문별 기여', '']
    lines += [f"- [[papers/{x['paper_id']}]] · {x['role']}: {x['explanation']}" for x in r['idea']['contributions']]
    lines += ['', '## 사전 비교 기준', '', '```json', dump(r['policy']), '```', '',
        '## 고정 실험 조건', '', '```json', dump(r['conditions']), '```']
    lines += ['', '## 현재 개선축과 수정 범위', '', '```json',dump(r.get('axis_scope',{'status':'legacy_axis_unbound'})), '```']
    lines += ['', '## 논문 성공 조건과 로컬 전제 비교', '', '```json',dump(r.get('application_readiness',{'status':'legacy_record_no_readiness_assessment'})), '```']
    for a in r['attempts']:
        lines += ['', f"## 시도 {a['ordinal']} · {a['id']} · {a['status']}", '',
            f"변경: {a['change']}", '', f"가설: {a['hypothesis']}", '', f"이유: {a['reason']}", '',
            '```json', dump({'diagnostic': a['diagnostic'], 'review': a['review'], 'result': a['result']}), '```']
    lines += ['', '## 보존할 관찰·원인 가설·재검토 조건', '', '```json', dump(r['lessons']), '```', '',
        '원인 가설은 확정 원인이 아닙니다. 점수 향상 후보도 재현·채택 검토 전에는 최고 실험을 대체하지 않습니다.', '']
    return '\n'.join(lines)
