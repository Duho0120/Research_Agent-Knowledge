"""Typed requests for information, reading and execution; none self-authorize."""
from .contracts import obj,array,STRING
from .store import uid,now
from .approval import create_request

TYPES=('state_confirmation','execution_permission','paper_search','source_review','deeper_reading')
FOLLOWUP_SCHEMA=obj({'kind':{'type':'string','enum':list(TYPES)},'query':STRING,'reason':STRING,'blocking_for_plan':{'type':'boolean'}})

def validate_followups(needs):
    if not isinstance(needs,list) or len(needs)>3:raise ValueError('At most three typed followups required')
    seen=set()
    for n in needs:
        if n.get('kind') not in TYPES or any(not isinstance(n.get(k),str) or not n[k].strip() for k in ('query','reason')) or not isinstance(n.get('blocking_for_plan'),bool):
            raise ValueError('Explicit followup type, question, reason and blocking flag required')
        key=(n['kind'],n['query'].strip().lower())
        if key in seen:raise ValueError('Duplicate followup')
        seen.add(key)

def queue_followups(store,needs,*,source_kind,source_id,model):
    validate_followups(needs)
    result=[]
    for need in needs:
        old=next((r for r in store.all('followup') if r['source_kind']==source_kind and r['source_id']==source_id and r['need']==need),None)
        if old:result.append(old);continue
        r={'id':uid('FU'),'created_at':now(),'source_kind':source_kind,'source_id':source_id,'need':need,
           'status':'pending_user_response','external_search_authorized':False,'execution_authorized':False,'request_id':None}
        if need['kind']=='paper_search':
            req=create_request(store,origin='agent',operation='search',question=need['query'],reason=need['reason'],external=True,model=model,max_calls=2,max_images=0)
            req['source_followup_id']=r['id'];store.put('request',req);r['request_id']=req['id']
        store.put('followup',r);result.append(r)
    return result
