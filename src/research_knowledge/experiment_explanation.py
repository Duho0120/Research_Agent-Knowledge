"""Shared, source-bound explanations for experiment records and graph nodes."""
from copy import deepcopy
from math import isfinite

from .insights import require_text, signature
from .store import dump, now

TEXT_FIELDS = ('question', 'change', 'baseline', 'candidate', 'conditions',
               'interpretation', 'next_action')
SOURCE_KINDS = {'experiment_memory', 'experiment_plan_outcome', 'audit_result'}


def resolve_number(record, pointer):
    if not isinstance(pointer, str) or not pointer.startswith(('/metrics/','/fold_results/')):
        raise ValueError('Measurement reference must point into source metrics')
    value = record
    try:
        for key in pointer[1:].split('/'):
            key = key.replace('~1', '/').replace('~0', '~')
            value = value[int(key)] if isinstance(value, list) else value[key]
    except (KeyError, IndexError, ValueError, TypeError) as exc:
        raise ValueError('Measurement reference does not exist') from exc
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        raise ValueError('Measurement reference requires a finite number')
    return value


def validate(explanation, record):
    if not isinstance(explanation,dict):
        raise ValueError('Structured explanation required')
    require_text(explanation, TEXT_FIELDS)
    limits = explanation.get('limitations')
    if not isinstance(limits, list) or not limits or any(not isinstance(x, str) or not x.strip() for x in limits):
        raise ValueError('Explicit limitations required')
    terms = explanation.get('terms', {})
    if not isinstance(terms, dict) or any(not isinstance(k, str) or not isinstance(v, str) or not k.strip() or not v.strip() for k, v in terms.items()):
        raise ValueError('Terms require readable names and definitions')
    rows = explanation.get('comparisons')
    if not isinstance(rows, list):
        raise ValueError('Explicit comparisons list required; use an empty list for missing measurements')
    for row in rows:
        require_text(row, ('label', 'metric'))
        if row.get('direction') not in {'min', 'max'}:
            raise ValueError('Explicit metric direction required')
        if row.get('mode', 'absolute') == 'absolute':
            require_text(row,('baseline_ref','candidate_ref'))
            for field in ('baseline_ref', 'candidate_ref'):
                resolve_number(record, row[field])
        elif row['mode'] == 'gain':
            # Explicit gain uses the convention positive=improvement.
            require_text(row,('gain_ref',))
            resolve_number(record, row['gain_ref'])
        else:
            raise ValueError('Unknown comparison representation')
    measurements=explanation.get('measurements',[])
    if not isinstance(measurements,list):
        raise ValueError('Explicit measurement rows required')
    for row in measurements:
        require_text(row,('label','value_ref'))
        resolve_number(record,row['value_ref'])
    return explanation


def record_observation(store, *, project_id, key, observation, metrics, conditions,
                       verification, provenance, explanation):
    """Normal entry point for a measured observation with a readable explanation."""
    require_text(locals(), ('project_id', 'key', 'observation', 'verification', 'provenance'))
    if not isinstance(metrics, dict) or not isinstance(conditions, dict):
        raise ValueError('Explicit measurements and conditions required')
    identifier = 'EM-' + signature([project_id, key])[:24]
    record = dict(id=identifier, project_id=project_id, status='recorded',
                  observation=observation, metrics=deepcopy(metrics), conditions=deepcopy(conditions),
                  verification=verification, source_provenance=provenance,
                  explanation=deepcopy(explanation))
    validate(explanation, record)
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute("SELECT payload FROM records WHERE kind='experiment_memory' AND id=?", (identifier,)).fetchone()
        if row:
            import json
            old = json.loads(row[0])
            if signature(old) != signature(record):
                raise ValueError('Observation key already contains different measurements or explanation')
        else:
            store.put_in(db, 'experiment_memory', record)
    from .round_memory import bind_knowledge
    bind_knowledge(store, project_id, 'experiment_memory', identifier)
    return record


def attach_explanation(store, *, source_kind, source_id, explanation, author):
    """Add a versioned explanation without altering historical measurements."""
    if source_kind not in SOURCE_KINDS:
        raise ValueError('Experimental source required')
    require_text({'author': author}, ('author',))
    source = store.get(source_kind, source_id)
    validate(explanation, source)
    revision = signature(source)
    key = 'EX-' + signature([source_kind, source_id, revision, explanation, author])[:24]
    content = dict(id=key, source_kind=source_kind, source_id=source_id,
                   source_sha256=revision, explanation=deepcopy(explanation), author=author)
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute("SELECT payload FROM records WHERE kind='record_explanation' AND id=?", (key,)).fetchone()
        if row:
            import json
            return json.loads(row[0])
        # A writer may have changed the source since the caller read it.
        row = db.execute('SELECT payload FROM records WHERE kind=? AND id=?', (source_kind, source_id)).fetchone()
        import json
        if row is None or signature(json.loads(row[0])) != revision:
            raise ValueError('Source changed before explanation commit')
        content['created_at'] = now()
        store.put_in(db, 'record_explanation', content)
    return content


def describe(store, source_kind, source_id):
    source = store.get(source_kind, source_id)
    revision = signature(source)
    explanation = source.get('explanation')
    author = 'recorded_with_outcome' if explanation else None
    matches = [r for r in store.all('record_explanation')
               if r['source_kind'] == source_kind and r['source_id'] == source_id]
    matching = [r for r in matches if r['source_sha256'] == revision]
    if matching:
        latest = max(matching, key=lambda r: (r['created_at'], r['id']))
        explanation, author = latest['explanation'], latest['author']
    if not explanation:
        return dict(status='needs_explanation' if not matches else 'needs_recheck',
                    source_kind=source_kind, source_id=source_id,
                    sections=[dict(label='이 기록에서 아직 설명되지 않은 부분',
                                   text='비교한 기존 방식과 후보, 실행 조건, 결과의 의미를 구조화해 기록해야 합니다.')],
                    comparisons=[], terms={},
                    original_text=source.get('observation') or source.get('note') or '',
                    execution_authority=False)
    try:
        validate(explanation, source)
    except (ValueError, KeyError, TypeError):
        return dict(status='needs_recheck', source_kind=source_kind, source_id=source_id,
                    sections=[dict(label='설명 재확인 필요', text='설명에 연결된 수치 또는 출처 구조가 변경됐습니다.')],
                    comparisons=[], terms={}, execution_authority=False)
    rows = []
    for item in explanation['comparisons']:
        direction = item['direction']
        if item.get('mode', 'absolute') == 'absolute':
            baseline = resolve_number(source, item['baseline_ref'])
            candidate = resolve_number(source, item['candidate_ref'])
            gain = baseline - candidate if direction == 'min' else candidate - baseline
        else:
            baseline = candidate = None
            gain = resolve_number(source, item['gain_ref'])
        verdict = '개선' if gain > 0 else '악화' if gain < 0 else '차이 없음'
        rows.append(dict(label=item['label'], metric=item['metric'], direction=direction,
                         baseline=baseline, candidate=candidate, gain=gain, result=verdict,
                         source_refs={k: v for k, v in item.items() if k.endswith('_ref')}))
    labels = dict(question='무엇을 알아보려 했나', change='무엇을 바꿨나',
                  baseline='비교한 기존 방식', candidate='시험한 후보', conditions='어떤 조건에서 비교했나',
                  interpretation='이 결과를 어떻게 해석하나', next_action='이 결과를 다음에 어떻게 쓰나')
    sections = [dict(label=labels[k], text=explanation[k]) for k in TEXT_FIELDS]
    sections.append(dict(label='해석의 한계', text=' '.join(explanation['limitations'])))
    return dict(status='source_bound_explanation', source_kind=source_kind, source_id=source_id,
                source_sha256=revision, author=author, sections=sections, comparisons=rows,
                terms=deepcopy(explanation.get('terms', {})),
                measurements=[dict(label=row['label'],value=resolve_number(source,row['value_ref']),source_ref=row['value_ref'])
                              for row in explanation.get('measurements',[])],
                interpretation_is_author_supplied=True, execution_authority=False)


def markdown(description):
    lines = []
    for section in description['sections']:
        lines += ['## ' + section['label'], '', section['text'], '']
    if description['comparisons']:
        lines += ['## 원기록에 연결된 비교 수치', '',
                  '| 비교 | 지표 | 기존 방식 | 후보 | 결과 |', '|---|---|---:|---:|---|']
        for row in description['comparisons']:
            baseline = '절대값 미기록' if row['baseline'] is None else f"{row['baseline']:.6f}"
            candidate = '절대값 미기록' if row['candidate'] is None else f"{row['candidate']:.6f}"
            label = row['label'].replace('|', '/')
            direction = '낮을수록 좋음' if row['direction'] == 'min' else '높을수록 좋음'
            lines.append(f"| {label} | {row['metric']} ({direction}) | {baseline} | {candidate} | {row['result']} {abs(row['gain']):.6f} |")
        lines += ['', '지표별 방향은 비교 기록에 명시됩니다. 차이는 같은 비교 안에서만 계산합니다.', '']
    if description.get('measurements'):
        lines += ['', '## 입력된 측정값', '']
        lines += ['- '+row['label']+' — '+str(row['value']) for row in description['measurements']]
    if description['terms']:
        lines += ['## 용어 풀이', ''] + ['- ' + k + ' — ' + v for k, v in description['terms'].items()]
    if description.get('original_text'):
        lines += ['', '## 기존 원문 기록', '', description['original_text']]
    return '\n'.join(lines)
