"""Additional evidence needs are queued; model text never grants external-search authority."""
from .store import uid,now,digest


def queue_reading_needs(store,*,analysis_id,task_id=None,needs):
    source=store.get('analysis',analysis_id)
    existing={r['need_sha256']:r for r in store.all('reading_need') if r['analysis_id']==analysis_id}
    result=[]
    for need in needs:
        if not isinstance(need,str) or not need.strip():continue
        need=need.strip();key=digest(need.encode())
        if key in existing:result.append(existing[key]);continue
        record={'id':uid('RN'),'analysis_id':analysis_id,'task_id':task_id,'paper_id':source['paper_id'],
                'experiment_id':source['experiment_id'],'need':need,'need_sha256':key,'created_at':now(),
                'status':'pending_evidence_resolution','external_search_authorized':False,
                'resolution_note':'Inspect already stored evidence first; any agent-initiated external search needs a separate user decision'}
        store.put('reading_need',record);existing[key]=record;result.append(record)
    return result
