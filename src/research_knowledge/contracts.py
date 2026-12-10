"""Source coverage and typed separation of paper statements from experiment interpretation."""
from __future__ import annotations
from collections import defaultdict
from .store import digest, dump

CONTRACT_VERSION = 3


def obj(fields):
    return {"type":"object","properties":fields,"required":list(fields),"additionalProperties":False}


def array(items):
    return {"type":"array","items":items}


STRING={"type":"string"}
STRINGS=array(STRING)
ANALYSIS_SCHEMA=obj({
    "claims":array(obj({"scope":{"type":"string","enum":["paper_only"]},"text":STRING,"evidence_id":STRING,"quote":STRING,"conditions":STRING})),
    "application_interpretations":array(obj({"text":STRING,"evidence_ids":STRINGS,"context_basis":STRING,"uncertainty":STRING})),
    "hypotheses":array(obj({"title":STRING,"change":STRING,"conditions":STRING,"test":STRING,"reject_if":STRING,"evidence_ids":STRINGS})),
    "visual_observations":array(obj({"evidence_id":STRING,"interpretation":STRING})),
    "limitations":STRINGS,
    "paper_review":obj({"research_question":STRING,"method_summary":STRING,"main_findings":STRING,"applicability_limits":STRING,"unreviewed_components":STRINGS}),
    "additional_reading_required":STRINGS,
})


def validate_separation(output, selected, context=None):
    import re
    lookup={e['id']:e for e in selected}
    for c in output['claims']:
        if c.get('scope')!='paper_only' or not isinstance(c.get('conditions'),str) or not c['conditions'].strip():
            raise ValueError('Paper-only scope and conditions required for each paper statement')
        for marker in re.findall(r'trial_\d+|현재\s*실험|우리\s*실험',c['text'],flags=re.I):
            if marker.casefold() not in c['quote'].casefold():
                raise ValueError('Experiment-specific wording must be separated from paper claims')
        experiment_id=(context or {}).get('experiment_id')
        if (isinstance(experiment_id,str) and len(experiment_id)>=4
                and experiment_id.casefold() in c['text'].casefold()
                and experiment_id.casefold() not in c['quote'].casefold()):
            raise ValueError('Experiment-specific wording must be separated from paper claims')
    interpretations=output.get('application_interpretations')
    if not isinstance(interpretations,list):
        raise ValueError('Separate application interpretations list required')
    for item in interpretations:
        for field in ('text','context_basis','uncertainty'):
            if not isinstance(item.get(field),str) or not item[field].strip():
                raise ValueError('Application interpretation requires context and uncertainty')
        refs=item.get('evidence_ids')
        if not isinstance(refs,list) or not refs or not set(refs).issubset(lookup):
            raise ValueError('Application references must come from supplied evidence')
        item['origin']='model_application_interpretation_not_paper_fact'
        item['verification']='unverified'
    review=output.get('paper_review')
    if not isinstance(review,dict) or any(not isinstance(review.get(k),str) or not review[k].strip() for k in ('research_question','method_summary','main_findings','applicability_limits')):
        raise ValueError('Structured paper review required')
    if not isinstance(review.get('unreviewed_components'),list) or not isinstance(output.get('additional_reading_required'),list):
        raise ValueError('Unread or uncertain components must be explicit')
    return output


def full_text_evidence(store, paper_id):
    paper=store.get('paper',paper_id)
    pages=defaultdict(list)
    for e in store.all('evidence'):
        if e['paper_id']==paper_id and e['kind']=='text' and not e.get('superseded'):
            pages[e['page']].append(e)
    if not pages:
        raise ValueError('No original native text blocks; full-text mode cannot silently use partial retrieval')
    result=[]
    for page,items in sorted(pages.items()):
        # Raw extraction IDs preserve original order and characters. No truncation or compression.
        items.sort(key=lambda e:e['id'])
        text='\n'.join(e['text'] for e in items)
        spans=[];offset=0
        for item in items:
            spans.append({'evidence_id':item['id'],'start':0,'end':len(item['text']),'assembled_start':offset,'assembled_end':offset+len(item['text']),
                          'page':page,'bbox':item['bbox']})
            offset+=len(item['text'])+1
        identifier='FP-'+digest((paper_id+':'+str(page)+':'+text).encode())[:20]
        record={'id':identifier,'paper_id':paper_id,'kind':'full_page_text','page':page,
                'bbox':[min(x['bbox'][0] for x in items),min(x['bbox'][1] for x in items),max(x['bbox'][2] for x in items),max(x['bbox'][3] for x in items)],
                'text':text,'asset':None,'method':'stored_text_blocks_complete_page','source_methods':sorted({e.get('method','unknown') for e in items}),'quality':'reading_order_unverified',
                'source_spans':spans,'source_ids':[e['id'] for e in items],
                'section':'full_page_source','vision_attached':False}
        store.put('evidence',record);result.append(record)
    if sum(len(e['text']) for e in result)>250000:
        raise ValueError('Paper exceeds single-call full-text limit; use explicitly scoped page batches, never silent clipping')
    return result


def coverage_record(store, paper_id, selected, *, mode, images):
    paper=store.get('paper',paper_id)
    originals=[e for e in store.all('evidence') if e['paper_id']==paper_id and e['kind']=='text' and not e.get('superseded')]
    ids={e['id'] for e in originals}
    lengths={e['id']:len(e['text']) for e in originals}
    covered=set()
    for e in selected:
        if e['id'] in ids and len(e['text'])>=lengths[e['id']]:covered.add(e['id'])
        for span in e.get('source_spans',[]):
            if span['evidence_id'] in ids and span.get('assembled_end',span.get('end',0))<=len(e['text']) and span.get('end',0)-span.get('start',0)>=lengths[span['evidence_id']]:
                covered.add(span['evidence_id'])
    image_pages=sorted({e['page'] for e in selected if e['id'] in images})
    native_ids={e['id'] for e in originals if e.get('method')!='ocr'}
    ocr_ids=ids-native_ids
    return {'mode':mode,'pdf_pages':paper['page_count'],'text_pages_supplied':sorted({e['page'] for e in selected if e.get('text')}),
            'visual_pages_supplied':image_pages,'extracted_source_blocks':len(ids),'extracted_blocks_fully_supplied':len(covered),
            'native_source_blocks':len(native_ids),'native_blocks_fully_supplied':len(native_ids & covered),
            'ocr_source_blocks':len(ocr_ids),'ocr_blocks_fully_supplied':len(ocr_ids & covered),
            'native_source_chars':sum(len(e['text']) for e in originals if e['id'] in native_ids),
            'native_chars_fully_supplied':sum(len(e['text']) for e in originals if e['id'] in covered & native_ids),
            'complete_native_text_supplied':bool(native_ids and native_ids.issubset(covered)),
            'complete_extracted_text_supplied':bool(ids and ids==covered),
            'pages_without_extracted_text':[p['page'] for p in paper.get('pages',[]) if p.get('text_status')=='needs_ocr'],
            'note':'Input coverage only. Not proof of reading, semantic correctness, OCR accuracy, or verified experiment applicability.'}
