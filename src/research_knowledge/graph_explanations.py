"""Explicit concept explanations and scoped numerical highlights for graph readers.

No keyword guessing or cross-condition global leaderboard. Condition equivalence
is declared by the recorder; numerical validation is not semantic verification.
"""
from copy import deepcopy
from math import isclose
from .insights import require_text,signature
from .store import now
from .knowledge_documents import dependencies,current


def save_concept(store, *, project_id, key, name, summary, mechanism, procedure,
                 example, limitations, sources, author):
    require_text(locals(),('project_id','key','name','summary','mechanism','example','limitations','author'))
    if not isinstance(procedure,list) or not procedure or any(not isinstance(x,str) or not x.strip() for x in procedure):
        raise ValueError('Explicit operational steps required')
    if not isinstance(sources,list) or not sources:raise ValueError('Concept source references required')
    deps=[]
    for ref in sources:
        r=store.get(ref['kind'],ref['id'])
        if r.get('project_id',project_id)!=project_id:raise ValueError('Cross-project concept needs transfer review')
        deps.append(dict(kind=ref['kind'],id=ref['id'],sha256=signature(r)))
    payload=dict(project_id=project_id,key=key,name=name,summary=summary,mechanism=mechanism,
                 procedure=deepcopy(procedure),example=example,example_is_illustrative=True,
                 limitations=limitations,dependencies=deps,author=author,
                 verification='source_linked_caller_explanation_not_semantic_proof',execution_authority=False)
    cid='KC-'+signature(payload)[:24]
    existing=[r for r in store.all('knowledge_concept') if r['id']==cid]
    return existing[0] if existing else store.put('knowledge_concept',dict(payload,id=cid,created_at=now()))


def bind_concepts(store, *, project_id, source_kind, source_id, concept_ids):
    r=store.get(source_kind,source_id)
    if r.get('project_id',project_id)!=project_id:raise ValueError('Concept binding project mismatch')
    if not isinstance(concept_ids,list) or not concept_ids or len(set(concept_ids))!=len(concept_ids):
        raise ValueError('Distinct concept references required')
    for cid in concept_ids:
        c=store.get('knowledge_concept',cid)
        if c['project_id']!=project_id or not current(store,c['dependencies']):raise ValueError('Concept stale or project mismatch')
    payload=dict(project_id=project_id,source_kind=source_kind,source_id=source_id,concept_ids=concept_ids,
                 dependencies=dependencies(store,source_kind,r),execution_authority=False)
    key='CB-'+signature(payload)[:24]
    existing=[x for x in store.all('concept_binding') if x['id']==key]
    return existing[0] if existing else store.put('concept_binding',dict(payload,id=key,created_at=now()))


def concept_views(store,kind,key):
    bindings=[b for b in store.all('concept_binding') if b['source_kind']==kind and b['source_id']==key and current(store,b['dependencies'])]
    if not bindings:return []
    latest=max(bindings,key=lambda b:(b['created_at'],b['id']));result=[]
    for cid in latest['concept_ids']:
        c=store.get('knowledge_concept',cid)
        if current(store,c['dependencies']):result.append(deepcopy(c))
    return result


def save_comparison(store, *, project_id, key, title, metric, direction, conditions,
                    source_kind, source_id, entries, author):
    require_text(locals(),('project_id','key','title','metric','source_kind','source_id','author'))
    if direction not in {'min','max'}:raise ValueError('Explicit metric direction required')
    if not isinstance(conditions,dict) or not conditions:raise ValueError('Explicit fixed comparison conditions required')
    if source_kind not in {'experiment_memory','audit_result','experiment_plan_outcome'}:raise ValueError('Measured comparison source required')
    from .candidate_lineage import source_record
    from .experiment_explanation import resolve_number
    source=source_record(store,{'kind':source_kind,'id':source_id},project_id)
    if not isinstance(entries,list) or len(entries)<2:raise ValueError('At least two comparison entries required')
    deps=[dict(kind=source_kind,id=source_id,sha256=signature(source))];seen=set()
    for entry in entries:
        require_text(entry,('kind','id','value_ref','label'))
        if entry['kind'] not in {'idea_candidate','idea_attempt','baseline'}:raise ValueError('Explicit candidate, attempt or baseline required')
        identity=(entry['kind'],entry['id'])
        if identity in seen:raise ValueError('Duplicate comparison member')
        seen.add(identity);resolve_number(source,entry['value_ref'])
        if entry['kind']!='baseline':
            target=store.get(entry['kind'],entry['id'])
            if target['project_id']!=project_id:raise ValueError('Comparison member belongs to another project')
            deps.append(dict(kind=entry['kind'],id=entry['id'],sha256=signature(target)))
    payload=dict(project_id=project_id,key=key,title=title,metric=metric,direction=direction,
        conditions=deepcopy(conditions),source_kind=source_kind,source_id=source_id,entries=deepcopy(entries),dependencies=deps,
        author=author,scope='caller_declared_same_conditions_numeric_comparison_not_global_ranking',execution_authority=False)
    cid='CG-'+signature(payload)[:24]
    old=[r for r in store.all('graph_comparison') if r['id']==cid]
    return old[0] if old else store.put('graph_comparison',dict(payload,id=cid,created_at=now()))


def comparison_views(store,project_id):
    from .experiment_explanation import resolve_number
    latest={}
    for g in store.all('graph_comparison'):
        if g['project_id']!=project_id:continue
        if g['key'] not in latest or (g['created_at'],g['id'])>(latest[g['key']]['created_at'],latest[g['key']]['id']):latest[g['key']]=g
    out=[]
    for g in latest.values():
        v=deepcopy(g);v['source_current']=current(store,g['dependencies']);v['best_ids']=[];v['values']=[]
        if v['source_current']:
            r=store.get(g['source_kind'],g['source_id'])
            v['values']=[dict(e,value=resolve_number(r,e['value_ref'])) for e in g['entries']]
            best=(min if g['direction']=='min' else max)(e['value'] for e in v['values'])
            v['best_ids']=[e['id'] for e in v['values'] if isclose(e['value'],best,rel_tol=1e-12,abs_tol=1e-12)]
        out.append(v)
    return out
