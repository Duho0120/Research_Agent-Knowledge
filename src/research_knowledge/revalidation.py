"""Recheck recorded output locally, preserving every rejection and original response."""
from copy import deepcopy
from .analysis import validate_output
from .contracts import validate_separation
from .diagnostics import diagnose
from .store import uid,now,dump,digest


def revalidate_recorded_analysis(store,analysis_id):
    parent=store.get('analysis',analysis_id)
    if parent['status']!='failed' or parent.get('failure_diagnostic',{}).get('reason_code')!='claim_quote_not_in_source':
        raise ValueError('Only a diagnosed quotation-source failure can enter this local revalidation')
    if any(a.get('source_analysis_id')==analysis_id and a.get('origin')=='local_revalidation_of_recorded_output' for a in store.all('analysis')):
        raise ValueError('Already revalidated; inspect the recorded result instead')
    call=store.get('usage',parent['usage_id'])
    if call['status']!='invalid_output' or call.get('response_status')!='completed':
        raise ValueError('A completed, tracked provider response is required')
    candidate=store.get('provider_output',parent['candidate_output_id'])
    if candidate['analysis_id']!=analysis_id or candidate['usage_id']!=call['id'] or candidate['format']!='parsed_json':
        raise ValueError('Recorded candidate does not belong to this completed call')
    selected=[store.get('evidence',eid) for eid in parent['selected_evidence_ids']]
    for e in selected:e['vision_attached']=e['id'] in parent.get('coverage',{}).get('visual_evidence_ids',[])
    # coverage records contain pages, not image IDs. Recover attachment IDs from
    # the approved image count and immutable full-page image selection instead.
    images=[e for e in selected if e.get('asset')]
    if len(images)!=call['image_count']:raise ValueError('Cannot establish the original image attachment set')
    for e in images:e['vision_attached']=True
    lookup={e['id']:e for e in selected};output=deepcopy(candidate['content'])
    accepted=[];corrections=[];rejected=[]
    norm=lambda text:' '.join(text.split())
    for index,claim in enumerate(output['claims'],1):
        quote=claim.get('quote');current=lookup.get(claim.get('evidence_id'))
        if not isinstance(quote,str) or len(quote.strip())<12:
            rejected.append({'original_index':index,'claim':deepcopy(claim),'reason':'missing_nontrivial_quote'});continue
        if current and norm(quote) in norm(current['text']):
            accepted.append(claim);continue
        matches=[e for e in selected if norm(quote) in norm(e['text'])]
        if len(matches)==1:
            previous=claim.get('evidence_id');claim['evidence_id']=matches[0]['id']
            corrections.append({'original_index':index,'from_evidence_id':previous,'to_evidence_id':matches[0]['id'],
                                'page':matches[0]['page'],'quote_unchanged':True,'claim_text_unchanged':True,
                                'reason':'unique_exact_quote_in_already_supplied_source'})
            accepted.append(claim)
        else:
            rejected.append({'original_index':index,'claim':deepcopy(claim),'reason':'no_unique_exact_quote_in_supplied_source'})
    output['claims']=accepted
    audit={'id':uid('RV'),'parent_analysis_id':analysis_id,'source_usage_id':call['id'],
           'candidate_output_id':candidate['id'],'candidate_sha256':digest(dump(candidate['content']).encode()),
           'created_at':now(),'method':'unique_exact_source_rebinding_and_explicit_exclusion_no_fuzzy_or_quote_rewrite',
           'original_claims':len(candidate['content']['claims']),'retained_claims':len(accepted),
           'source_corrections':corrections,'rejected_claims':rejected,'new_provider_calls':0,
           'human_review':False,'status':'checking'}
    try:
        if not accepted:raise ValueError('No source-grounded claims remain')
        validate_output(output,selected);validate_separation(output,selected)
    except Exception as exc:
        audit.update(status='rejected',diagnostic=diagnose(exc,'local_revalidation'))
        return store.put('revalidation',audit)
    a=deepcopy(parent)
    a.update(id=uid('A'),created_at=now(),status='analyzed_unverified',origin='local_revalidation_of_recorded_output',
             source_analysis_id=analysis_id,source_usage_id=call['id'],revalidation_id=audit['id'],
             claims=output['claims'],hypotheses=[],visual_observations=output.get('visual_observations',[]),
             application_interpretations=output.get('application_interpretations',[]),paper_review=output.get('paper_review'),
             limitations=output.get('limitations',[])+['Local exact-source revalidation excludes unresolved claims; this is not human source approval.'],
             additional_reading_required=output.get('additional_reading_required',[]),
             local_revalidation_audit={'source_corrections':corrections,'rejected_claims':rejected},
             interpretation_status='pending_evidence_review',planning_eligible=False)
    for key in ('failure_diagnostic','cache_key'):a.pop(key,None)
    for proposal in output['hypotheses']:
        h=dict(proposal,id=uid('H'),paper_id=a['paper_id'],analysis_id=a['id'],experiment_id=a['experiment_id'],
               status='pending_evidence_review',origin='model_proposal',created_at=now(),
               claim_ids=[c['id'] for c in a['claims'] if c['evidence_id'] in proposal['evidence_ids']],
               review_status='pending',evidence_review_status='pending_evidence_review',planning_eligible=False)
        store.put('hypothesis',h);a['hypotheses'].append(h['id'])
    from .reading import queue_reading_needs
    store.put('analysis',a)
    a['reading_need_ids']=[r['id'] for r in queue_reading_needs(store,analysis_id=a['id'],needs=a.get('additional_reading_required',[]))]
    store.put('analysis',a)
    audit.update(status='revalidated_unverified',derived_analysis_id=a['id'])
    store.put('revalidation',audit)
    return audit
