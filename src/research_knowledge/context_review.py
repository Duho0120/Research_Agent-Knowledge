"""Declared experiment-condition comparisons, never predicted scientific gain."""
from copy import deepcopy
from .store import uid,now,dump
from .insights import signature,require_text
from .experiment_plans import seal,record

KINDS={'experiment_memory','learning_result','audit_result','literature_exploration'}


def source(store,project_id,kind,key):
    if kind not in KINDS:raise ValueError('Unsupported experimental context source')
    r=store.get(kind,key)
    project=r.get('project_id')
    if project and project!=project_id:raise ValueError('Context source belongs to another project')
    bound=any(b['project_id']==project_id and b['source_kind']==kind and b['source_id']==key for b in store.all('knowledge_binding'))
    if project!=project_id and not bound:raise ValueError('Explicit same-project source binding required')
    if not isinstance(r.get('conditions',{}),dict):raise ValueError('Source conditions must be a mapping')
    return r


def compare(saved,current,required):
    if not isinstance(saved,dict) or not isinstance(current,dict):raise ValueError('Explicit source and current conditions required')
    if (not isinstance(required,list) or not required or len(set(required))!=len(required)
            or any(not isinstance(k,str) or not k.strip() for k in required)):
        raise ValueError('Explicit distinct required condition names required')
    if any(not isinstance(k,str) or not k.strip() for k in set(saved)|set(current)):
        raise ValueError('Condition keys must be nonempty strings')
    rows=[]
    # Compare every supplied key, not only a hand-picked matching subset.
    for key in sorted(set(saved)|set(current)|set(required)):
        known=key in saved and key in current and saved[key] is not None and current[key] is not None
        status='unknown' if not known else ('same' if signature(saved[key])==signature(current[key]) else 'changed')
        rows.append({'condition':key,'status':status,'source_present':key in saved,'current_present':key in current,
            'source_value':deepcopy(saved.get(key)),'current_value':deepcopy(current.get(key))})
    changed=[r['condition'] for r in rows if r['status']=='changed'];unknown=[r['condition'] for r in rows if r['status']=='unknown']
    return {'rows':rows,'changed':changed,'unknown':unknown,
        'route':'needs_condition_review' if changed or unknown else 'same_declared_conditions',
        'saved_score_directly_comparable_under_declarations':not changed and not unknown,
        'future_effect_established':False,'execution_authority':False,
        'verification':'caller-declared values only; no semantic equivalence, live-state discovery or causal proof'}


def prepare(store,*,project_id,source_kind,source_id,current_conditions,required_conditions,reason):
    require_text({'project_id':project_id,'reason':reason},('project_id','reason'))
    r=source(store,project_id,source_kind,source_id)
    result=compare(r.get('conditions',{}),current_conditions,required_conditions)
    row=seal(store,'context_review',{'id':uid('CR'),'created_at':now(),'project_id':project_id,
        'source_kind':source_kind,'source_id':source_id,'source_sha256':signature(r),
        'source_conditions':deepcopy(r.get('conditions',{})),'current_conditions':deepcopy(current_conditions),
        'required_conditions':deepcopy(required_conditions),'reason':reason,'comparison':result,'execution_authority':False})
    from .round_memory import bind_knowledge,index_project
    bind_knowledge(store,project_id,'context_review',row['id']);index_project(store,project_id)
    return row


def checked(store,key,*,project_id=None,current_conditions=None):
    r=record(store,'context_review',key)
    if project_id is not None and project_id!=r['project_id']:raise ValueError('Context review belongs to another project')
    old=source(store,r['project_id'],r['source_kind'],r['source_id'])
    if signature(old)!=r['source_sha256']:raise ValueError('Experiment observation changed; refresh context review')
    if current_conditions is not None and signature(current_conditions)!=signature(r['current_conditions']):
        raise ValueError('Current experiment conditions changed; refresh context review')
    if compare(r['source_conditions'],r['current_conditions'],r['required_conditions'])!=r['comparison']:
        raise ValueError('Context comparison differs from sealed declarations')
    return r


def projection(store,key):
    r=record(store,'context_review',key)
    try:checked(store,key);current=True
    except ValueError:current=False
    return {'review':r,'source_current':current,'use':'condition-scoped reference only; re-evaluate current conditions before reuse','execution_authority':False}


def markdown(store,key):
    return '# 실험 조건 대조\n\n조건 일치는 미래 개선이나 실행 허가가 아닙니다.\n\n```json\n'+dump(projection(store,key))+'\n```\n'


INSTRUCTIONS=(' Compare cited past experiment observations with evidence_context_review. '
 'Changed or unknown conditions mean old scores cannot be transferred as current-task measured gains. '
 'Matching caller-declared conditions is reference comparability only, never proof of future improvement, novelty or execution permission. '
 'Do not discard a useful paper because local conditions differ; propose an informative diagnostic or explicit adaptation when justified. '
 'Use only task-supplied condition names and values, not fixed modality, model, environment or evaluation defaults.')
