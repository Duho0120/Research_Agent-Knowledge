"""Explicit current-axis scope. Local review records do not control the live agent."""
from copy import deepcopy
import json
from .store import uid,now,dump
from .insights import signature,require_text,exact_basis
from .experiment_plans import record

VERSION=1
MODES={'support_current_axis','review_current_axis'}


def head_id(project_id,experiment_id):return 'AXH-'+signature([project_id,experiment_id])[:24]


def active(store,project_id,experiment_id):
    try:return store.get('axis_head',head_id(project_id,experiment_id))
    except ValueError:return None


def validate_spec(spec):
    require_text(spec,('project_id','experiment_id','experiment_revision','baseline_revision','provenance'))
    require_text(spec.get('current_axis',{}),('id','label','rationale'))
    if spec.get('search_mode') not in MODES:raise ValueError('Explicit axis search mode required')
    rows=spec.get('elements')
    if not isinstance(rows,list) or not rows:raise ValueError('Explicit pipeline elements and baseline values required')
    ids=[]
    for row in rows:
        require_text(row,('id','description'))
        if 'value' not in row:raise ValueError('Every element needs an explicit baseline value')
        signature(row['value']);ids.append(row['id'])
    if len(ids)!=len(set(ids)):raise ValueError('Distinct element IDs required')
    targets=spec.get('allowed_targets');fixed=spec.get('fixed_elements')
    if any(not isinstance(x,list) or any(not isinstance(v,str) or not v.strip() for v in x) or len(set(x))!=len(x) for x in [targets,fixed]):
        raise ValueError('Explicit distinct allowed-target and fixed-element lists required')
    if set(targets)&set(fixed) or set(targets)|set(fixed)!=set(ids):raise ValueError('Every element must be either changeable or fixed, never both')
    if spec['search_mode']=='support_current_axis' and not targets:raise ValueError('Current-axis support needs at least one changeable target')
    if spec['search_mode']=='review_current_axis' and targets:raise ValueError('Axis-review mode cannot authorize application changes')


def _seal(r):return dict(r,record_sha256=signature(r))


def register(store,*,spec,parent_scope_id=None,transition_id=None):
    """Register a caller-supplied snapshot; no automatic live-state discovery."""
    validate_spec(spec)
    h=active(store,spec['project_id'],spec['experiment_id']);prior=None;transition=None
    if h:
        if parent_scope_id!=h['scope_id']:raise ValueError('Current parent scope required; do not overwrite newer axis state')
        prior=record(store,'axis_scope',parent_scope_id)
        # Domain/algorithm keywords never decide whether a direction changed.
        changed=prior['spec']['current_axis']!=spec['current_axis']
        if not changed and transition_id:raise ValueError('A transition cannot be reused for an unchanged axis')
        if changed:
            if not transition_id:raise ValueError('Changing the axis requires a separately reviewed transition')
            transition=record(store,'axis_transition',transition_id)
            if transition['status']!='approved' or transition.get('used_scope_id') or transition['base_scope_id']!=parent_scope_id:
                raise ValueError('Unchanged unused approved transition required')
            if transition['new_axis']!=spec['current_axis'] or transition['allowed_targets']!=spec['allowed_targets'] or transition['fixed_elements']!=spec['fixed_elements']:
                raise ValueError('New axis or change scope differs from reviewed transition')
            if transition['base_sha256']!=prior['record_sha256']:raise ValueError('Transition base changed')
            for ref in transition['evidence']:
                if signature(evidence_record(store,ref['kind'],ref['id']))!=ref['sha256']:raise ValueError('Transition evidence changed before activation')
            if prior['spec']['elements']!=spec['elements'] or prior['spec']['baseline_revision']!=spec['baseline_revision'] or prior['spec']['experiment_revision']!=spec['experiment_revision']:
                raise ValueError('Transition must not silently change baseline values or experiment revision')
    elif parent_scope_id or transition_id:raise ValueError('Initial snapshot cannot claim a nonexistent parent')
    r=_seal({'id':uid('AX'),'created_at':now(),'schema_version':VERSION,'spec':deepcopy(spec),
        'project_id':spec['project_id'],'experiment_id':spec['experiment_id'],'parent_scope_id':parent_scope_id,
        'transition_id':transition_id,'verification':'caller_supplied_scope_not_live_state_or_semantic_verification',
        'execution_authority':False,'original_agent_modified':False})
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        raw=db.execute("SELECT payload FROM records WHERE kind='axis_head' AND id=?",(head_id(r['project_id'],r['experiment_id']),)).fetchone()
        current=json.loads(raw[0]) if raw else None
        if current!=h:raise ValueError('Axis state changed concurrently')
        store.put_in(db,'axis_scope',r)
        store.put_in(db,'axis_head',{'id':head_id(r['project_id'],r['experiment_id']),'scope_id':r['id'],'scope_sha256':r['record_sha256'],
            'project_id':r['project_id'],'experiment_id':r['experiment_id'],'execution_authority':False})
        if transition:
            changed={k:v for k,v in transition.items() if k!='record_sha256'}
            changed.update(used_scope_id=r['id'],activated_at=now());store.put_in(db,'axis_transition',_seal(changed))
    archive(store,'axis_scope',r)
    if transition:archive(store,'axis_transition',store.get('axis_transition',transition_id))
    return r


def archive(store,kind,r):
    from .round_memory import bind_knowledge,index_project
    bind_knowledge(store,r['project_id'],kind,r['id']);index_project(store,r['project_id'])
    return r


def checked(store,key,*,project_id=None,experiment_id=None,experiment_revision=None,baseline_revision=None):
    r=record(store,'axis_scope',key);s=r['spec'];validate_spec(s)
    for key,value in [('project_id',project_id),('experiment_id',experiment_id),('experiment_revision',experiment_revision),('baseline_revision',baseline_revision)]:
        if value is not None and s[key]!=value:raise ValueError('Axis snapshot differs from supplied '+key)
    h=active(store,r['project_id'],r['experiment_id'])
    if not h or h['scope_id']!=r['id'] or h['scope_sha256']!=r['record_sha256']:raise ValueError('Axis snapshot is no longer current; refresh the question and scope')
    return r


def query_target(scope,target):
    s=scope['spec'];require_text({'target':target},('target',))
    allowed=s['allowed_targets'] if s['search_mode']=='support_current_axis' else [x['id'] for x in s['elements']]
    if target not in allowed:raise ValueError('Query target is outside the current axis scope')


def candidate_relation(scope,row):
    require_text(row,('axis_reason',))
    if row.get('axis_relation') not in {'supports_current_axis','axis_transition_candidate','unrelated_or_unclear'}:
        raise ValueError('Explicit paper-to-axis relation required')
    if row['decision']=='inspect_now':
        query_target(scope,row.get('target_element'))
        if scope['spec']['search_mode']=='support_current_axis' and row['axis_relation']!='supports_current_axis':
            raise ValueError('Other-axis candidates must be registered for separate review, not read as current-axis adoption')


def validate_change(scope,change_spec):
    s=scope['spec']
    if s['search_mode']!='support_current_axis':raise ValueError('Axis-review search cannot become an application trial')
    if not isinstance(change_spec,dict):raise ValueError('Explicit target element and complete proposed state required')
    require_text(change_spec,('target_element','reason'))
    target=change_spec['target_element'];query_target(scope,target)
    before={x['id']:x['value'] for x in s['elements']};after=change_spec.get('proposed_state')
    if not isinstance(after,dict) or set(after)!=set(before):raise ValueError('Proposed state must include every frozen element exactly once')
    changed=[key for key in before if signature(before[key])!=signature(after[key])]
    if changed!=[target]:raise ValueError('Only the named target element may change; all other elements must remain fixed')
    return {'target_element':target,'before':deepcopy(before[target]),'after':deepcopy(after[target]),
        'fixed_element_ids':[key for key in before if key!=target],'proposed_state_sha256':signature(after),
        'verification':'declared_state_diff_not_actual_code_or_runtime_diff','execution_authority':False}


def evidence_record(store,kind,key):
    if kind=='application_readiness':
        from .application_readiness import checked as checked_readiness
        return checked_readiness(store,key)
    if kind=='literature_exploration':return record(store,kind,key)
    return store.get(kind,key)


def propose_transition(store,scope_id,*,new_axis,allowed_targets,fixed_elements,reason,evidence,expected_benefit,risks,comparison):
    base=checked(store,scope_id);require_text(new_axis,('id','label','rationale'))
    require_text({'reason':reason,'expected_benefit':expected_benefit,'risks':risks,'comparison':comparison},('reason','expected_benefit','risks','comparison'))
    if new_axis==base['spec']['current_axis']:raise ValueError('A transition must name a different axis')
    probe=deepcopy(base['spec']);probe.update(current_axis=new_axis,allowed_targets=allowed_targets,fixed_elements=fixed_elements,search_mode='support_current_axis');validate_spec(probe)
    if not isinstance(evidence,list) or not evidence:raise ValueError('Transition needs source-linked observations or paper evidence')
    refs=[]
    for ref in evidence:
        if ref.get('kind')=='evidence':
            e=store.get('evidence',ref['id']);exact_basis({'evidence_id':e['id'],'quote':ref['quote']},{e['id']:e})
            if e.get('superseded'):raise ValueError('Transition evidence superseded')
            r=e
        elif ref.get('kind') in {'literature_exploration','application_readiness','experiment_memory'}:
            r=evidence_record(store,ref['kind'],ref['id'])
            if r.get('project_id')!=base['project_id']:raise ValueError('Transition observation belongs to another project')
        else:raise ValueError('Unsupported transition evidence kind')
        refs.append({'kind':ref['kind'],'id':ref['id'],'sha256':signature(r)})
    result=store.put('axis_transition',_seal({'id':uid('AXT'),'created_at':now(),'project_id':base['project_id'],
        'base_scope_id':scope_id,'base_sha256':base['record_sha256'],'new_axis':deepcopy(new_axis),
        'allowed_targets':deepcopy(allowed_targets),'fixed_elements':deepcopy(fixed_elements),'reason':reason,
        'evidence':refs,'expected_benefit':expected_benefit,'risks':risks,'comparison':comparison,
        'status':'pending_user_review','used_scope_id':None,'execution_authority':False,'original_agent_modified':False}))
    return archive(store,'axis_transition',result)


def review_transition(store,key,*,decision,note):
    """Trusted user's concrete decision. Model recommendations cannot call this autonomously."""
    r=record(store,'axis_transition',key);base=checked(store,r['base_scope_id'])
    if r['status']!='pending_user_review' or decision not in {'approve','hold','reject'}:raise ValueError('Pending transition and explicit user decision required')
    require_text({'note':note},('note',))
    if base['record_sha256']!=r['base_sha256']:raise ValueError('Transition base changed')
    for ref in r['evidence']:
        if signature(evidence_record(store,ref['kind'],ref['id']))!=ref['sha256']:raise ValueError('Transition evidence changed; review a fresh proposal')
    r={k:v for k,v in r.items() if k!='record_sha256'}
    r.update(status={'approve':'approved','hold':'held','reject':'rejected'}[decision],user_note=note,decided_at=now())
    return archive(store,'axis_transition',store.put('axis_transition',_seal(r)))


INSTRUCTIONS=('Use the explicit axis_scope as the experiment-change boundary. In support_current_axis mode, target only allowed_targets, '
 'keep all other pipeline elements fixed, and use current failures/questions to find useful source mechanisms. '
 'Paper domains are unrestricted: another field may supply a relevant mechanism for the SAME allowed target. '
 'A related title, different field, or attractive paper does not authorize an axis switch. Register other-axis leads as axis_transition_candidate for separate review. '
 'In review_current_axis mode, investigate whether another axis is justified but do not produce an application trial. '
 'Name exactly which element a query or idea could inform. Respect unknown history and caller-supplied state limits. '
 'A model suggestion is not user transition approval. IDs and declared state differences do not prove the actual runtime changed only that element.')


def memory_projection(store,kind,key):
    r=record(store,kind,key)
    if kind=='axis_scope':
        h=active(store,r['project_id'],r['experiment_id'])
        return {'scope':r,'current':bool(h and h['scope_id']==r['id']),'execution_authority':False,
                'use':'caller-supplied current or historical axis scope, not live-agent state'}
    base=record(store,'axis_scope',r['base_scope_id'])
    h=active(store,base['project_id'],base['experiment_id'])
    refs_current=all(signature(store.get(x['kind'],x['id']))==x['sha256'] for x in r['evidence'])
    return {'transition':r,'base_is_current':bool(h and h['scope_id']==base['id']),
            'evidence_current':refs_current,'execution_authority':False,
            'use':'pending/approved transition record; approval is separate from activation and experiment execution'}


def markdown(store,kind,key):
    r=memory_projection(store,kind,key)
    return '# 개선축과 변경 범위\n\n모델 제안·로컬 검토 기록이며 기존 에이전트 상태나 실행 권한이 아닙니다.\n\n```json\n'+dump(r)+'\n```\n'
