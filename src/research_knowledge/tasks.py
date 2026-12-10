"""Tracked high-cost JSON tasks shared by discovery screening and critical review."""
from time import perf_counter
from .approval import authorize,reserve_call
from .store import uid,now,dump
from .telemetry import new_call,finish_call

IMAGE_MAX_BYTES=50_000
IMAGE_MIN_DIMENSION=360
IMAGE_JPEG_QUALITIES=(85,75,65,55,45,35,25)


def _bounded_image(path,*,max_bytes=IMAGE_MAX_BYTES,min_dimension=IMAGE_MIN_DIMENSION):
    """Extraction crops a region around a caption, not just the figure itself (it falls back
    to a full-page-width band when no embedded image rect is nearby), so a 'figure' asset is
    often most of a page and can run 100-150KB - two or three of those alone blow the whole
    call's byte budget before any text is counted. Re-encode a copy for the API call only;
    the original extracted asset on disk is never modified, so citations/paths stay valid.
    PNG re-encoding of a downscaled chart can grow rather than shrink (dithering-like noise
    from resampling compresses worse than the original's clean edges), and shrinking pixels
    enough to hit a byte target destroys text legibility well before PNG gets there. JPEG's
    quality parameter instead trades fidelity for size at a fixed resolution, so stepping
    quality down is tried before any resizing, keeping full resolution in the common case."""
    raw=path.read_bytes()
    if len(raw)<=max_bytes:return raw,'image/png'
    try:
        from io import BytesIO
        from PIL import Image
        with Image.open(path) as opened:
            image=opened.convert('RGB')
    except Exception:
        return raw,'image/png'
    width,height=image.size
    while True:
        for quality in IMAGE_JPEG_QUALITIES:
            buffer=BytesIO();image.save(buffer,format='JPEG',quality=quality,optimize=True);data=buffer.getvalue()
            if len(data)<=max_bytes:return data,'image/jpeg'
        if max(width,height)<=min_dimension:return data,'image/jpeg'
        width,height=int(width*0.85),int(height*0.85)
        image=image.resize((max(1,width),max(1,height)),Image.LANCZOS)


def run_json_task(store,request_id,*,paper_id,experiment_id,stage,provider,payload,schema,instructions,validate,operation='analyze',visual_evidence=None,citation_sources=None):
    paper=store.get('paper',paper_id) if paper_id else None
    req=authorize(store,request_id,operation=operation,paper_sha=paper['sha256'] if paper else None,external=True)
    if provider.model!=req['scope']['model']:
        raise ValueError('Provider model differs from approved model')
    # Images are explicit stored assets, accounted before provider invocation.
    import base64
    visuals=list(visual_evidence or [])
    if len({e['id'] for e in visuals})!=len(visuals):raise ValueError('Duplicate visual evidence')
    citation_rows=None
    if citation_sources is not None:
        from .citation_spans import prepare,RULE
        citation_sources=list(citation_sources)
        schema,payload,citation_rows=prepare(schema,payload,citation_sources)
        instructions+=RULE
    import json
    payload_text=json.dumps(payload,ensure_ascii=False,separators=(',',':')) if citation_rows is not None else dump(payload)
    content=[{'type':'input_text','text':payload_text}]
    for item in visuals:
        e=store.get('evidence',item['id'])
        path=(store.root/e['asset']).resolve() if e.get('asset') else None
        if e.get('paper_id')!=paper_id or e.get('superseded') or path is None or not path.is_relative_to(store.root) or not path.is_file():
            raise ValueError('Visual evidence must be a current asset inside this paper store')
        image_bytes,image_mime=_bounded_image(path)
        content += [{'type':'input_text','text':'Source image evidence '+e['id']},
                    {'type':'input_image','image_url':'data:'+image_mime+';base64,'+base64.b64encode(image_bytes).decode('ascii')}]
    preflight=getattr(provider,'preflight',None)
    if callable(preflight):preflight(instructions=instructions,content=content,schema=schema,name=stage)
    record={'id':uid('T'),'request_id':request_id,'paper_id':paper_id,'experiment_id':experiment_id,'stage':stage,
            'created_at':now(),'status':'started','model':provider.model,'planning_eligible':False}
    call=new_call(request_id=request_id,paper_id=paper_id,experiment_id=experiment_id,analysis_id=record['id'],model=provider.model,images=len(visuals),attempt=1)
    if operation=='synthesize':
        record['paper_ids']=[p['paper_id'] for p in req['scope']['source_manifest']['papers']]
        call['paper_ids']=list(record['paper_ids'])
        call['shared_multi_paper_cost']=True
    if operation=='consult':
        record['paper_ids']=list(req['scope']['source_manifest'].get('paper_ids',[]))
        call['paper_ids']=list(record['paper_ids'])
        call['shared_multi_paper_cost']=len(record['paper_ids'])>1
    call['stage']=stage
    reserve_call(store,request_id,paper_sha=paper['sha256'] if paper else None,images=len(visuals),call_record=call,operation=operation)
    store.put('task',record);start=perf_counter();usage={};status='provider_failed';error=None
    from .diagnostics import preserve_candidate,preserve_raw,diagnose
    phase="provider_response_or_json"
    from .transport import bind_progress
    restore_progress=bind_progress(provider,store,call)
    try:
        output,usage=provider.json_call(instructions=instructions,content=content,schema=schema,name=stage)
        status='invalid_output'
        record['candidate_output_id']=preserve_candidate(store,call,output)['id']
        if citation_rows is not None:
            from .citation_spans import resolve
            phase='citation_span_resolution'
            output,selections=resolve(output,citation_rows,citation_sources)
            resolved={'id':call['id']+'-citations','task_id':record['id'],'candidate_output_id':record['candidate_output_id'],
                      'selections':selections,'output':output,'planning_eligible':False}
            store.put('citation_resolution',resolved);record['citation_resolution_id']=resolved['id']
        phase='task_output_validation';validate(output)
        record.update(status='completed',output=output)
        status='succeeded'
    except Exception as exc:
        error=type(exc).__name__;record.update(status='failed',error_type=error,failure_diagnostic=diagnose(exc,phase))
        call['failure_diagnostic']=record['failure_diagnostic']
    except BaseException as exc:
        error=type(exc).__name__;status='interrupted';record.update(status='interrupted',error_type=error)
        raise
    finally:
        restore_progress()
        raw_output=preserve_raw(store,call,provider)
        if raw_output:record['raw_output_id']=raw_output['id']
        if status=='provider_failed' and getattr(provider,'last_metadata',{}).get('response_status')=='completed':
            status='invalid_output'
        usage=usage or getattr(provider,'last_usage',{})
        record.update(usage_id=call['id'],finished_at=now())
        finish_call(store,call,started=start,status=status,raw_usage=usage,metadata=getattr(provider,'last_metadata',{}),error_type=error)
        store.put('task',record)
    return record
