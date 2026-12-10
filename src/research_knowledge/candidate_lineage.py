"""Source-bound candidate lineage. Color describes motivation, never permission."""
from copy import deepcopy

from .insights import require_text, signature
from .store import now

SOURCE_TYPES = {
    'evidence': 'paper',
    'experiment_memory': 'experiment',
    'audit_result': 'experiment',
    'experiment_plan_outcome': 'experiment',
}


def source_record(store, ref, project_id):
    if ref.get('kind') not in SOURCE_TYPES:
        raise ValueError('Resolve wiki/interpretation references to original paper evidence or measured observations')
    record = store.get(ref['kind'], ref['id'])
    if record.get('project_id', project_id) != project_id:
        raise ValueError('Cross-project source needs an explicit transfer record')
    if ref['kind'] == 'evidence':
        if record.get('superseded'):
            raise ValueError('Superseded paper evidence needs recheck')
        if record.get('paper_id') is None:
            raise ValueError('Paper evidence identity required')
    elif ref['kind'] == 'experiment_memory':
        if record.get('status') != 'recorded':
            raise ValueError('Recorded experimental observation required')
    elif ref['kind'] == 'audit_result':
        if record.get('status') != 'completed':
            raise ValueError('Completed experimental observation required')
    elif record.get('status') not in {'user_reported_completed', 'user_reported_failed'}:
        raise ValueError('An unexecuted plan is not an experimental observation')
    if ref.get('quote') and ' '.join(ref['quote'].split()) not in ' '.join(record.get('text', '').split()):
        raise ValueError('Candidate quote differs from its original evidence')
    return record


def register_candidate(store, *, project_id, key, title, proposed_change,
                       mechanism, conditions, target_element, motivation,
                       sources, parents=None, change_reason=None,
                       target_system='experiment_pipeline', index_for_retrieval=True, decision_context=None, insight_ref=None):
    require_text(locals(), ('project_id', 'key', 'title', 'proposed_change',
                           'mechanism', 'conditions', 'target_element'))
    if motivation not in {'paper', 'experiment', 'mixed'}:
        raise ValueError('Explicit direct motivation required')
    if target_system not in {'experiment_pipeline', 'research_tooling'}:
        raise ValueError('Explicit target system required')
    if not sources or not isinstance(sources, list):
        raise ValueError('Original sources are required')
    bound = []
    for ref in sources:
        require_text(ref, ('kind', 'id', 'reason'))
        if ref.get('role') not in {'primary', 'supporting'}:
            raise ValueError('Explicit primary/supporting role required')
        record = source_record(store, ref, project_id)
        bound.append(dict(deepcopy(ref), source_sha256=signature(record), origin=SOURCE_TYPES[ref['kind']]))
    if len({(r['kind'], r['id']) for r in bound}) != len(bound):
        raise ValueError('Duplicate source reference')
    primary = {r['origin'] for r in bound if r['role'] == 'primary'}
    expected = {'paper', 'experiment'} if motivation == 'mixed' else {motivation}
    if primary != expected:
        raise ValueError('Direct motivation must match primary source origins')
    parents = list(parents or [])
    if len(parents) != len(set(parents)):
        raise ValueError('Duplicate parent candidate')
    if parents and not isinstance(change_reason, str):
        raise ValueError('A derived candidate needs an explicit change reason')
    if parents and not change_reason.strip():
        raise ValueError('A derived candidate needs an explicit change reason')
    for parent in parents:
        old = store.get('idea_candidate', parent)
        if old['project_id'] != project_id or old['target_system'] != target_system:
            raise ValueError('Parent candidate belongs to another project or target system')
    candidate_id = 'IC-' + signature([project_id, key])[:24]
    if candidate_id in parents:
        raise ValueError('Candidate cannot be its own parent')
    content = dict(project_id=project_id, key=key, title=title, proposed_change=proposed_change,
                   mechanism=mechanism, conditions=conditions, target_element=target_element,
                   motivation=motivation, sources=bound, parents=parents,
                   change_reason=change_reason, target_system=target_system,
                   execution_authority=False)
    if decision_context is not None:
        if not isinstance(decision_context,dict):raise ValueError('Structured decision context required')
        content['decision_context']=deepcopy(decision_context)
    if insight_ref is not None:
        insight=store.get('research_insight',insight_ref['id'])
        if insight['project_id']!=project_id or signature(insight.get('output'))!=insight_ref['output_sha256']:
            raise ValueError('Insight source changed or belongs to another project')
        content['insight_ref']=deepcopy(insight_ref)
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute("SELECT payload FROM records WHERE kind='idea_candidate' AND id=?", (candidate_id,)).fetchone()
        if row:
            import json
            old = json.loads(row[0])
            if old['content_sha256'] != signature(content):
                raise ValueError('Candidate is immutable; register a derived candidate for a changed idea')
            return old
        result = dict(content, id=candidate_id, created_at=now(), content_sha256=signature(content))
        store.put_in(db, 'idea_candidate', result)
    from .round_memory import bind_knowledge
    if index_for_retrieval:
        bind_knowledge(store, project_id, 'idea_candidate', candidate_id)
    return result


def record_attempt(store, *, candidate_id, attempt_key, outcome, source, conditions):
    """Repeated execution references the same candidate, preserving its motivation."""
    candidate = store.get('idea_candidate', candidate_id)
    require_text(locals(), ('attempt_key', 'outcome', 'conditions'))
    if outcome not in {'improved', 'regressed', 'inconclusive', 'execution_failed'}:
        raise ValueError('Explicit measured or failed execution outcome required')
    record = source_record(store, source, candidate['project_id'])
    if SOURCE_TYPES[source['kind']] != 'experiment':
        raise ValueError('Attempt outcome needs an experimental record')
    attempt_id = 'IA-' + signature([candidate['project_id'], attempt_key])[:24]
    content = dict(project_id=candidate['project_id'], candidate_id=candidate_id,
                   attempt_key=attempt_key, outcome=outcome, source=deepcopy(source),
                   source_sha256=signature(record), conditions=conditions, execution_authority=False)
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute("SELECT payload FROM records WHERE kind='idea_attempt' AND id=?", (attempt_id,)).fetchone()
        if row:
            import json
            old = json.loads(row[0])
            if old['content_sha256'] != signature(content):
                raise ValueError('Attempt key already belongs to another immutable execution result')
            return old
        result = dict(content, id=attempt_id, created_at=now(), content_sha256=signature(content))
        store.put_in(db, 'idea_attempt', result)
    return result


# Research_Agent's own pipeline-stage graph (desktop_knowledge.py's TARGET_STAGES) only
# connects a candidate to a stage node when target_element names one of its specific slots.
# A paper-search request already declares a broad method category up front (the axis's own
# current_axis.id); translate the ones that map onto exactly one pipeline stage so the idea
# shows up connected there instead of floating with no stage link at all. research_strategy
# spans model/feature/training broadly, so no single stage is the right target for it.
PAPER_METHOD_TARGET_ELEMENTS = {
    'model_architecture': 'model_definition',
    'feature_engineering': 'feature_representation',
    'data_loading': 'data_load',
    'training_procedure': 'training_procedure',
    'loss_objective': 'loss_objective',
}


def _paper_target_element(store, context):
    axis_scope_id = (context or {}).get('axis_scope_id')
    if not axis_scope_id:
        return 'unspecified'
    try:
        axis = store.get('axis_scope', axis_scope_id)
    except ValueError:
        return 'unspecified'
    method = ((axis.get('spec') or {}).get('current_axis') or {}).get('id')
    return PAPER_METHOD_TARGET_ELEMENTS.get(method, 'unspecified')


def register_insights(store, insight):
    candidates = []
    for idea in (insight.get('output') or {}).get('ideas', []):
        sources = []
        seen = set()
        for basis in idea['paper_basis']:
            if basis['evidence_id'] in seen:
                continue
            seen.add(basis['evidence_id'])
            sources.append(dict(kind='evidence', id=basis['evidence_id'], quote=basis['quote'],
                                role='primary', reason=basis['paper_statement']))
        candidates.append(register_candidate(store, project_id=insight['project_id'],
            key=insight['id'] + ':' + idea['id'], title=idea['title'],
            proposed_change=idea['proposed_change'], mechanism=idea['mechanism'],
            conditions=idea['transfer_conditions'], target_element=_paper_target_element(store, insight.get('context')),
            motivation='paper', sources=sources, index_for_retrieval=False,
            target_system=insight.get('context',{}).get('target_system','experiment_pipeline'),
            decision_context={**{k:deepcopy(idea[k]) for k in ('expected_benefit','differences','comparison','reject_if')},
                              'question':insight['context']['question'],'problem':insight['context'].get('problem'),
                              'experiment_context':deepcopy(insight['context']),'original_idea':deepcopy(idea)},
            insight_ref={'id':insight['id'],'idea_id':idea['id'],'output_sha256':signature(insight['output'])}))
    return [c['id'] for c in candidates]


def graph(store, project_id):
    from .experiment_explanation import describe
    nodes = {}
    edges = []
    candidates = {c['id']:c for c in store.all('idea_candidate') if c['project_id']==project_id}
    def ancestor_origins(candidate):
        origins=set()
        pending=list(candidate['parents'])
        seen=set()
        while pending:
            key=pending.pop()
            if key in seen:
                continue
            seen.add(key)
            parent=candidates.get(key)
            if parent:
                origins.update(ref['origin'] for ref in parent['sources'])
                pending.extend(parent['parents'])
        return sorted(origins)

    palette = {'paper': 'purple', 'experiment': 'yellow', 'mixed': 'yellow_purple'}
    for candidate in store.all('idea_candidate'):
        if candidate['project_id'] != project_id:
            continue
        key = candidate['id']
        fresh = True
        for ref in candidate['sources']:
            source_id = 'S:' + ref['kind'] + ':' + ref['id']
            try:
                record = source_record(store, ref, project_id)
                current = signature(record) == ref['source_sha256']
                text = (ref.get('quote') or record.get('text') or record.get('observation') or record.get('status', '')) if current else ref.get('quote', '출처가 변경되어 원래 기록을 재확인해야 합니다.')
            except ValueError:
                current = False
                text = 'source needs recheck'
            fresh = fresh and current
            nodes[source_id] = dict(id=source_id, type=ref['origin']+'_source',
                                    source_kind=ref['kind'], source_id=ref['id'], text=text,
                                    explanation=describe(store,ref['kind'],ref['id']) if ref['kind']!='evidence' and current else None)
            edges.append(dict(source=source_id, target=key, relation='motivates',
                              role=ref['role'], reason=ref['reason'], source_current=current))
        review_status='unreviewed';review_reason=None
        insight_key, _, idea_key = candidate['key'].partition(':')
        if insight_key.startswith('RI-'):
            try:
                insight=store.get('research_insight',insight_key)
                review_status=insight['status']
                for item in (insight.get('review_output') or {}).get('idea_reviews',[]):
                    if item['idea_id']==idea_key:
                        review_status=item['verdict'];review_reason=item.get('reason')
            except ValueError:
                review_status='source_missing'
        nodes[key] = dict(candidate, inherited_origins=ancestor_origins(candidate),
                          supporting_origins=sorted({ref['origin'] for ref in candidate['sources'] if ref['role']=='supporting'}),
                          review_status=review_status, review_reason=review_reason, type='candidate', color=palette[candidate['motivation']],
                          source_current=fresh, approval_status='not_inferred_from_provenance')
        for parent in candidate['parents']:
            edges.append(dict(source=parent, target=key, relation='derived_from', reason=candidate['change_reason']))
    for attempt in store.all('idea_attempt'):
        if attempt['project_id'] != project_id:
            continue
        ref = attempt['source']
        try:
            record = source_record(store, ref, project_id)
            current = signature(record) == attempt['source_sha256']
        except ValueError:
            current = False
        nodes[attempt['id']] = dict(attempt, type='attempt', source_current=current,
                                    explanation=describe(store,ref['kind'],ref['id']) if current else None)
        edges.append(dict(source=attempt['candidate_id'], target=attempt['id'], relation='tested_as'))
    from .knowledge_documents import document
    from .node_reading import reading_view
    for node in nodes.values():
        kind='idea_candidate' if node['type']=='candidate' else 'idea_attempt' if node['type']=='attempt' else node['source_kind']
        key=node['id'] if node['type'] in {'candidate','attempt'} else node['source_id']
        node['document']=document(store,kind,key)
        node['source_current']=node.get('source_current',True) and node['document']['source_current']
        if node.get('source_current') is False:
            node['document'].update(status='needs_recheck',source_current=False,sections=[],comparisons=[],measurements=[])
        node['reading']=reading_view(node)
    from .graph_explanations import comparison_views
    comparisons=comparison_views(store,project_id)
    for node in nodes.values():
        node['best_in']=[dict(id=g['id'],title=g['title'],metric=g['metric'],direction=g['direction'],conditions=g['conditions']) for g in comparisons if node['id'] in g['best_ids']]
    return dict(schema_version=3, project_id=project_id, nodes=list(nodes.values()), edges=edges, comparisons=comparisons,
                classification_basis='primary original sources, not reading location or retry count',
                execution_authority=False)


def link_plan(store, candidate_id, plan_id):
    from .experiment_plans import record
    candidate=store.get('idea_candidate',candidate_id)
    plan=record(store,'experiment_plan',plan_id)
    if candidate['project_id']!=plan['project_id']:
        raise ValueError('Plan and candidate belong to different projects')
    key='CPL-'+signature(plan_id)[:24]
    link=dict(id=key,project_id=plan['project_id'],candidate_id=candidate_id,
              plan_id=plan_id,plan_sha256=plan['record_sha256'])
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute("SELECT payload FROM records WHERE kind='candidate_plan_link' AND id=?",(key,)).fetchone()
        if row:
            import json
            if json.loads(row[0])!=link:
                raise ValueError('Plan candidate link already exists')
        else:
            store.put_in(db,'candidate_plan_link',link)
    return link


def attach_reported_outcome(store, outcome):
    if outcome['status']=='not_run':
        return
    for link in store.all('candidate_plan_link'):
        if link['plan_id']!=outcome['plan_id']:
            continue
        if link['plan_sha256']!=outcome['plan_sha256']:
            raise ValueError('Outcome plan differs from candidate-linked plan')
        # Reported completion alone does not establish measured improvement.
        record_attempt(store,candidate_id=link['candidate_id'],attempt_key=outcome['id'],
                       outcome='execution_failed' if outcome['status']=='user_reported_failed' else 'inconclusive',
                       source=dict(kind='experiment_plan_outcome',id=outcome['id']),
                       conditions=str(outcome['conditions']))
