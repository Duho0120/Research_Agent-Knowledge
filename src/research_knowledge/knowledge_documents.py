"""Role-specific, lossless projections shared by graph, Markdown and retrieval.

No model calls, automatic approvals or semantic proof. Human editorial additions
are separate source-version-bound records, never replacements for original facts.
"""
from copy import deepcopy
from .store import dump, now
from .insights import signature, require_text

from .document_guidance import GUIDANCE

IDEA_FIELDS = ('expected_benefit','differences','comparison','reject_if')
CONTRACTS = {
 'paper_evidence': ('source_content','context','limits'),
 'experiment_candidate': ('question','change','mechanism','conditions','differences','comparison','reject_if'),
 'experiment_result': ('question','change','conditions','interpretation','next_action'),
 'paper_understanding': ('mechanism','assumptions','task_differences','support','unreviewed_scope'),
 'topic_knowledge': ('claims','conflicts','open_questions','unreviewed_scope'),
}
LABELS = dict(question='현재 실험의 질문',problem='현재 문제와 진단',change='변경 대상과 적용 방법',
 mechanism='작동 원리와 기대 이유',conditions='적용 조건',differences='논문·기존 시도와의 차이',
 comparison='비교 방법',reject_if='중단·기각 기준',expected_benefit='기대 효과 · 아직 측정 전',
 baseline='비교한 기존 방식',candidate='시험한 후보',interpretation='결과 해석 · 원인 증명과 구분',
 next_action='다음 후보와 활용',limitations='해석 범위와 한계',source_content='논문 원문 · 저장된 문맥 전체',
 context='논문·페이지·추출 상태',limits='출처와 이해의 한계',assumptions='성립 조건',
 task_differences='현재 과제와의 차이',support='원문 근거',unreviewed_scope='미확인·미독해 범위',
 candidate_change='실험 변경 후보',claims='근거별 지식',conflicts='일치·상충 관계',
 open_questions='남은 질문',reading_assessment='읽은 범위와 부족한 근거',why='선택·보류 이유',
 paper_assessments='논문별 판단',cross_paper_findings='논문 간 공통점과 차이',
 paper_assessment='논문 적용 판단',experiment_plan='실험 계획',review='후속 검토',
 output='원본 구조화 내용',observation='기록된 관찰',metrics='측정값',provenance='측정 출처')


def text(value):
    if isinstance(value,str): return value
    return dump(value)


def dependencies(store, kind, record):
    refs=[(kind,record['id'])]
    if kind=='idea_candidate':
        refs += [(x['kind'],x['id']) for x in record['sources']]
        if record.get('insight_ref'): refs.append(('research_insight',record['insight_ref']['id']))
    elif kind=='idea_attempt':
        refs += [('idea_candidate',record['candidate_id']),(record['source']['kind'],record['source']['id'])]
    elif kind=='evidence': refs += [('paper',record['paper_id'])] if any(p['id']==record['paper_id'] for p in store.all('paper')) else []
    return [{'kind':k,'id':i,'sha256':signature(store.get(k,i))} for k,i in dict.fromkeys(refs)]


def current(store, deps):
    try:return all(signature(store.get(d['kind'],d['id']))==d['sha256'] for d in deps)
    except ValueError:return False


def add_editorial(store, *, kind, record_id, title, summary, sections, author, citations=None):
    """Reviewed/caller prose is versioned separately; exact citations prove location only."""
    require_text(locals(),('kind','record_id','title','summary','author'))
    record=store.get(kind,record_id)
    if not isinstance(sections,list) or not sections:raise ValueError('Substantive role-specific sections required')
    for row in sections:
        require_text(row,('label','text'))
        if row.get('basis') not in {'source_statement','interpretation','reported_observation'}:
            raise ValueError('Explicit statement/interpretation/observation distinction required')
        if row['basis']=='reported_observation' and kind not in {'idea_attempt','experiment_memory','experiment_plan_outcome','audit_result'}:
            raise ValueError('Paper or proposal text is not a reported observation')
        if row['basis']=='reported_observation':
            sk,si=(record['source']['kind'],record['source']['id']) if kind=='idea_attempt' else (kind,record_id)
            from .candidate_lineage import source_record
            source_record(store,{'kind':sk,'id':si},record['project_id'])
    citations=deepcopy(citations or [])
    allowed=set()
    if kind=='evidence':allowed.add(record_id)
    if kind=='idea_candidate':allowed.update(x['id'] for x in record['sources'] if x['kind']=='evidence')
    if kind=='idea_attempt':
        candidate=store.get('idea_candidate',record['candidate_id'])
        allowed.update(x['id'] for x in candidate['sources'] if x['kind']=='evidence')
    for c in citations:
        if c['evidence_id'] not in allowed:raise ValueError('Editorial citation outside original source scope')
        e=store.get('evidence',c['evidence_id'])
        if not c.get('quote') or c['quote'] not in e['text']:raise ValueError('Exact original quote required')
    if any(x['basis']=='source_statement' for x in sections) and not citations:
        raise ValueError('Source statements require original citations')
    payload=dict(kind=kind,record_id=record_id,title=title,summary=summary,sections=deepcopy(sections),
                 author=author,citations=citations,dependencies=dependencies(store,kind,record),
                 verification='caller_interpretation_exact_citation_presence_not_semantic_proof',execution_authority=False)
    known={(d['kind'],d['id']) for d in payload['dependencies']}
    for citation in citations:
        eid=citation['evidence_id']
        if ('evidence',eid) not in known:
            payload['dependencies'].append(dict(kind='evidence',id=eid,sha256=signature(store.get('evidence',eid))))
    key='DE-'+signature(payload)[:24]
    if any(x['id']==key for x in store.all('document_editorial')):return store.get('document_editorial',key)
    return store.put('document_editorial',dict(payload,id=key,created_at=now()))


def document(store,kind,key):
    r=store.get(kind,key);original=deepcopy(r)
    out=dict(schema_version=1,source_kind=kind,source_id=key,source_sha256=signature(r),
             title=r.get('title') or key,summary='',role=kind,sections=[],comparisons=[],measurements=[],
             references=[],links=[],missing_fields=[],source_current=True,execution_authority=False,
             content_origin='record_projection_no_new_model_call')
    values={}; refs=[]
    if kind=='idea_candidate':
        out['role']='experiment_candidate'
        from .candidate_lineage import source_record
        for ref in r['sources']:
            try:out['source_current'] &= signature(source_record(store,ref,r['project_id']))==ref['source_sha256']
            except ValueError:out['source_current']=False
        values=dict(question=(r.get('decision_context') or {}).get('question'),
                    problem=(r.get('decision_context') or {}).get('problem'),change=r['proposed_change'],
                    mechanism=r['mechanism'],conditions=r['conditions'])
        values.update({k:(r.get('decision_context') or {}).get(k) for k in IDEA_FIELDS})
        if r.get('insight_ref'):
            try:
                insight=store.get('research_insight',r['insight_ref']['id'])
                out['source_current'] &= signature(insight.get('output'))==r['insight_ref']['output_sha256']
            except ValueError:out['source_current']=False
        refs=r['sources']
        out['summary']=r['proposed_change']
        out['links']=[dict(kind='idea_candidate',id=x,relation='derived_from') for x in r['parents']]
        out['links'] += [dict(kind='idea_attempt',id=a['id'],relation='tested_as') for a in store.all('idea_attempt') if a['candidate_id']==key]
        if r.get('change_reason'):values['why']=r['change_reason']
    elif kind=='evidence':
        out['role']='paper_evidence'
        out['title']='논문 발췌 · '+str(r.get('page','미기록'))+'쪽'
        out['source_current']=not r.get('superseded',False)
        values=dict(source_content=r.get('text'),context={k:r.get(k) for k in ('paper_id','page','section','method','quality')},
                    limits='원문 위치·인용 확인은 의미적 지지나 우리 실험 효과의 증명이 아님.')
        refs=[dict(kind='evidence',id=key)]
        out['summary']='PDF '+str(r.get('page','미기록'))+'쪽의 저장된 원문 근거. 전체 문맥과 연결 후보를 함께 확인.'
        for candidate in store.all('idea_candidate'):
            if any(x['kind']=='evidence' and x['id']==key for x in candidate['sources']):out['links'].append(dict(kind='idea_candidate',id=candidate['id'],relation='motivates'))
    elif kind in {'idea_attempt','experiment_memory','experiment_plan_outcome','audit_result'}:
        out['role']='experiment_result'
        out['title']='실험 결과 · '+key
        sk,si=(r['source']['kind'],r['source']['id']) if kind=='idea_attempt' else (kind,key)
        source=store.get(sk,si)
        if kind=='idea_attempt':
            out['source_current']=signature(source)==r['source_sha256']
            out['links'].append(dict(kind='idea_candidate',id=r['candidate_id'],relation='tests'))
        from .experiment_explanation import describe,TEXT_FIELDS
        desc=describe(store,sk,si)
        if desc['status']=='source_bound_explanation':
            values={k:s['text'] for k,s in zip(TEXT_FIELDS,desc['sections'])}
            values['limitations']=desc['sections'][-1]['text']
            out['comparisons']=desc['comparisons'];out['measurements']=desc.get('measurements',[])
            out['terms']=desc.get('terms',{})
        else:values=dict(observation=source.get('observation') or source.get('note'),conditions=source.get('conditions'),metrics=source.get('metrics'))
        refs=[dict(kind=sk,id=si)]
        out['summary']=values.get('interpretation') or '측정과 조건의 원본 기록. 설명되지 않은 항목은 누락 상태로 표시.'
        # A source used to motivate a later candidate is a real subsequent link.
        for candidate in store.all('idea_candidate'):
            if any(x['kind']==sk and x['id']==si for x in candidate['sources']):out['links'].append(dict(kind='idea_candidate',id=candidate['id'],relation='motivates'))
    elif kind in {'research_insight','paper_synthesis'}:
        o=r.get('output') or {};out['role']='insight_collection'
        values={'question':r.get('context',{}).get('question'),'why':o.get('why'),'reading_assessment':o.get('reading_assessment'),
                'paper_assessments':o.get('paper_assessments'),'cross_paper_findings':o.get('cross_paper_findings')}
        for idea in o.get('ideas',[]):
            for field in ('proposed_change','mechanism','transfer_conditions',*IDEA_FIELDS):
                values[idea['id']+' / '+LABELS.get(field,field)]=idea.get(field)
            refs.extend(dict(kind='evidence',id=x['evidence_id']) for x in idea.get('paper_basis',[]))
        values['review']=r.get('review_output');out['title']=('논문 간 아이디어 종합' if kind=='paper_synthesis' else '질문별 실험 인사이트')+' · '+key;out['summary']=o.get('why','생성된 설명 없음')
    elif kind in {'paper_context','deep_reading'}:
        from .reading_context import memory_projection
        _,projection,ids=memory_projection(store,kind,key);o=r.get('output') or {}
        out['role']='paper_understanding' if kind=='deep_reading' else 'paper_context';values=deepcopy(o)
        out['title']=('논문 심층 읽기' if kind=='deep_reading' else '논문 전체 맥락 파악')+' · '+key
        out['summary']=o.get('main_argument') or o.get('mechanism','')
        refs=[dict(kind='evidence',id=i) for i in ids]
    elif kind=='wiki_head':
        from .llm_wiki import view
        v=view(store,key);o=v['revision']['content'];out['role']='topic_knowledge';out['source_current']=v['sources_current']
        out['title']=o['title'];values={k:o[k] for k in ('claims','conflicts','open_questions','unreviewed_scope')}
        out['summary']=o['title'];out['wiki_revision_id']=v['revision']['id']
    else:
        values={'output':r.get('output',r)};out['title']=r.get('title') or kind+' · '+key;out['summary']=out['title']
    out['sections']=[dict(key=k,label=LABELS.get(k,k),text=text(v),basis='source_statement' if kind=='evidence' and k=='source_content' else 'recorded_content') for k,v in values.items() if v not in (None,'',[],{})]
    out['record_sections']=deepcopy(out['sections'])
    out['missing_fields']=[k for k in CONTRACTS.get(out['role'],()) if not values.get(k)]
    for ref in refs:
        source=store.get(ref['kind'],ref['id'])
        out['references'].append(dict(kind=ref['kind'],id=ref['id'],source_sha256=signature(source),
             page=source.get('page'),paper_id=source.get('paper_id'),quote=ref.get('quote'),reason=ref.get('reason')))
    additions=[x for x in store.all('document_editorial') if x['kind']==kind and x['record_id']==key]
    if additions:
        valid=[x for x in additions if current(store,x['dependencies'])]
        if valid:
            a=max(valid,key=lambda x:(x['created_at'],x['id']))
            out.update(title=a['title'],summary=a['summary'],sections=deepcopy(a['sections']),editorial_id=a['id'],
                       editorial_author=a['author'],content_origin=a['verification'])
        else:out['editorial_status']='needs_recheck'
    out['status']='needs_recheck' if not out['source_current'] else ('partial_record' if out['missing_fields'] else 'source_linked_document')
    if not out['source_current']:
        out['summary']='출처 또는 연결 기록이 변경됨. 이전 결론을 재사용하기 전에 확인 필요.'
        out['sections']=[];out['comparisons']=[];out['measurements']=[]
    from .graph_explanations import concept_views
    out['concepts']=concept_views(store,kind,key) if out['source_current'] else []
    out['original_record']=original
    return out


def markdown(d):
    lines=['# '+d['title'],'',d['summary'],'','지식 설명·모델 검토는 실험 실행 허가나 측정된 개선이 아님.','',f"역할: {d['role']} · 상태: {d['status']}",'']
    if d.get('concepts'):
        lines+=['## 개념과 작동 원리','']
        for c in d['concepts']:
            lines += ['### '+c['name'],'',c['summary'],'',c['mechanism'],'']
            lines += [str(i+1)+'. '+step for i,step in enumerate(c['procedure'])]
            lines += ['','이해용 예시 · 실측 아님: '+c['example'],'','적용 한계: '+c['limitations'],'']
    for section in d['sections']:lines+=['## '+section['label'],'',section['text'],'']
    if d['comparisons']:
        lines+=['## 측정 비교','', '| 비교 | 지표·방향 | 기존 | 후보 | 차이 |','|---|---|---:|---:|---|']
        for c in d['comparisons']:
            f=lambda x:'절대값 미기록' if x is None else f'{x:.6f}'
            lines += [f"| {c['label'].replace('|','/')} | {c['metric']} · {'낮을수록 우수' if c['direction']=='min' else '높을수록 우수'} | {f(c['baseline'])} | {f(c['candidate'])} | {c['result']} {abs(c['gain']):.6f} |"]
    if d.get('terms'):lines+=['','## 용어 풀이','']+['- '+k+' — '+v for k,v in d['terms'].items()]
    if d['missing_fields']:lines+=['','## 아직 구조화되지 않은 정보','',', '.join(LABELS.get(k,k) for k in d['missing_fields']),'']
    lines+=['','## 출처와 후속 연결','']
    folders={'evidence':'evidence','idea_candidate':'idea_candidates','idea_attempt':'idea_attempts','experiment_memory':'experiment_notes','experiment_plan_outcome':'discussion_outcomes','audit_result':'audits'}
    for ref in d['references']:
        target=folders.get(ref['kind']);label='[['+target+'/'+ref['id']+']]' if target else ref['kind']+' / '+ref['id']
        lines+=['- '+label+' · '+str(ref.get('page') or '')]
    for link in d['links']:
        target=folders.get(link['kind']);label='[['+target+'/'+link['id']+']]' if target else link['id']
        lines+=['- '+link['relation']+' → '+label]
    lines+=['','<details><summary>원본 구조화 내용 · 요약에서 생략하지 않은 상세</summary>','','```json',dump(d['original_record']),'```','','</details>','']
    return '\n'.join(lines)
