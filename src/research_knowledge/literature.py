"""Need-driven literature registry. Registration is not a reading queue or source approval."""
import re
from copy import deepcopy
from .store import uid,now,dump
from .insights import signature,exact_basis,check_bundle,require_text
from .retrieval import expand_query

LEVELS={'metadata_only','overview_read','focused_read'}


def source_snapshot(store,kind,source_id):
    if kind not in {'paper','candidate'}:raise ValueError('Register a stored paper or bibliographic candidate')
    s=store.get(kind,source_id)
    keys=('id','title','doi','authors','landing_url','version_type') if kind=='candidate' else ('id','filename','sha256','original','page_count')
    return {k:s.get(k) for k in keys}


def register_literature(store,*,project_id,source_kind,source_id,reading_level,known_topics,possible_uses,open_questions,reading_note='',evidence_refs=None,bundle_id=None,origin='agent_reading_note'):
    if not project_id.strip() or reading_level not in LEVELS:raise ValueError('Project and explicit reading level required')
    for values in (known_topics,possible_uses,open_questions):
        if not isinstance(values,list) or any(not isinstance(x,str) or not x.strip() for x in values):raise ValueError('Explicit nonempty topic/use/question strings required')
    source=source_snapshot(store,source_kind,source_id);refs=deepcopy(evidence_refs or []);revisions={}
    if reading_level=='metadata_only':
        if refs or reading_note.strip() or bundle_id:raise ValueError('Unseen metadata cannot become a paper reading note')
    else:
        if source_kind!='paper' or not refs or not reading_note.strip():raise ValueError('Read notes require stored source passages and exact citations')
        for ref in refs:
            e=store.get('evidence',ref['evidence_id'])
            if e['paper_id']!=source_id or e.get('superseded'):raise ValueError('Reading reference is outside this paper or superseded')
            exact_basis(ref,{e['id']:e});revisions[e['id']]=signature(e)
    bundle_sha=None
    if reading_level=='focused_read':
        if not bundle_id:raise ValueError('Focused note must expose the actual reading scope')
        b=check_bundle(store,bundle_id)
        if b['paper_id']!=source_id or b['project_id']!=project_id or any(r['evidence_id'] not in b['evidence_ids'] for r in refs):raise ValueError('Focused note differs from its source/project scope')
        bundle_sha=b['bundle_sha256']
    older=[n for n in store.all('literature_note') if n['project_id']==project_id and n['source_kind']==source_kind and n['source_id']==source_id]
    previous=max(older,key=lambda n:n['created_at'])['id'] if older else None
    return store.put('literature_note',{'id':uid('LN'),'created_at':now(),'project_id':project_id,'source_kind':source_kind,'source_id':source_id,
        'source_snapshot':source,'source_sha256':signature(source),'reading_level':reading_level,
        'known_topics':deepcopy(known_topics),'possible_uses':deepcopy(possible_uses),'open_questions':deepcopy(open_questions),
        'reading_note':reading_note,'evidence_refs':refs,'evidence_revisions':revisions,'bundle_id':bundle_id,'bundle_sha256':bundle_sha,
        'previous_note_id':previous,'origin':origin,'verification':'metadata_or_model_reading_note_not_verified_fact',
        'possible_uses_are_hypotheses':True,'execution_authority':False,'automatic_reading':False})


def note_view(store,n):
    live=source_snapshot(store,n['source_kind'],n['source_id']);stale=signature(live)!=n['source_sha256']
    for eid,rev in n['evidence_revisions'].items():
        try:stale=stale or signature(store.get('evidence',eid))!=rev
        except ValueError:stale=True
    if n.get('bundle_id'):
        try:stale=stale or check_bundle(store,n['bundle_id'])['bundle_sha256']!=n['bundle_sha256']
        except ValueError:stale=True
    title=live.get('title') or live.get('filename') or n['source_id']
    from .source_policy import eligibility,candidate_gate
    material_gate=eligibility(store,n['source_id']) if n['source_kind']=='paper' else candidate_gate(store.get('candidate',n['source_id']))
    return {'note_id':n['id'],'project_id':n['project_id'],'source_kind':n['source_kind'],'source_id':n['source_id'],'title':title,
        'reading_level':'needs_recheck' if stale else n['reading_level'],'known_topics':n['known_topics'],'possible_uses':n['possible_uses'],
        'open_questions':n['open_questions'],'reading_note':None if stale else n['reading_note'],'evidence_refs':[] if stale else n['evidence_refs'],
        'source_stale':stale,'paper_only_policy':material_gate,'use':'literature_pointer_only_not_experiment_evidence','possible_uses_are_hypotheses':True,
        'execution_authority':False,'automatic_reading':False}


def registry_views(store,project_id):
    latest={}
    for n in store.all('literature_note'):
        if n['project_id']!=project_id:continue
        key=(n['source_kind'],n['source_id'])
        if key not in latest or n['created_at']>latest[key]['created_at']:latest[key]=n
    views=[]
    for n in latest.values():
        try:views.append(note_view(store,n))
        except ValueError:continue
    return sorted(views,key=lambda n:n['note_id'])


def registry_revision(store,project_id):return signature(registry_views(store,project_id))


def search_literature(store,project_id,query,*,limit=6):
    views=registry_views(store,project_id)
    terms=set(expand_query(query)['terms'])|set(re.findall(r'[가-힣]{2,}|[a-zA-Z][a-zA-Z0-9_]+',query.lower()))
    if not terms:return []
    with store.connect() as db:
        db.execute('CREATE VIRTUAL TABLE IF NOT EXISTS literature_fts USING fts5(id UNINDEXED, project_id UNINDEXED,text,tokenize="unicode61")')
        db.execute('DELETE FROM literature_fts WHERE project_id=?',(project_id,))
        for v in views:
            db.execute('INSERT INTO literature_fts VALUES (?,?,?)',(v['note_id'],project_id,'\n'.join([v['title']]+v['known_topics']+v['possible_uses']+v['open_questions']+([v['reading_note']] if v['reading_note'] else []))))
        expression=' OR '.join('"'+t.replace('"','""')+'"*' for t in sorted(terms))
        rows=db.execute('SELECT id,bm25(literature_fts) AS score FROM literature_fts WHERE literature_fts MATCH ? AND project_id=? ORDER BY score LIMIT ?',
                        (expression,project_id,max(1,min(int(limit),20)))).fetchall()
    by_id={n['note_id']:n for n in views}
    return [dict(by_id[r['id']],match_score=r['score'],ranking_scope='this_need_only_not_a_reading_queue') for r in rows]


def lookup_for_need(store,*,project_id,round_id,question,reason,query):
    data={'project_id':project_id,'round_id':round_id,'question':question,'reason':reason,'query':query}
    require_text(data,tuple(data))
    hits=search_literature(store,project_id,query)
    return store.put('literature_need',{'id':uid('NEED'),'created_at':now(),**data,'hits':hits,
        'status':'pointers_found' if hits else 'no_matching_registered_literature','registry_revision':registry_revision(store,project_id),
        'automatic_reading':False,'external_search_performed':False,'provider_calls':0,'execution_authority':False,
        'next_step':'Select only evidence relevant to this experiment need; inspect missing conditions before any idea proposal'})


def propose_need_reading(store,need_id,note_id,*,required_aspects,reason):
    need=store.get('literature_need',need_id)
    if need['registry_revision']!=registry_revision(store,need['project_id']):raise ValueError('Registered knowledge changed; refresh need lookup')
    selected=next((n for n in need['hits'] if n['note_id']==note_id),None)
    if not selected or not reason.strip() or not isinstance(required_aspects,list) or not required_aspects or any(not isinstance(x,str) or not x.strip() for x in required_aspects):raise ValueError('Explicit matched note and missing aspects required')
    action='inspect_stored_source' if selected['source_kind']=='paper' else 'obtain_full_text_with_permission'
    return store.put('reading_intent',{'id':uid('READ'),'created_at':now(),'need_id':need_id,'note_id':note_id,
        'source_kind':selected['source_kind'],'source_id':selected['source_id'],'required_aspects':deepcopy(required_aspects),'reason':reason,
        'action':action,'status':'proposed_not_executed','automatic_reading':False,'external_search_authorized':False,'provider_calls':0,
        'execution_authority':False,'rule':'A note is a pointer. Any new external research or paid reading requires its own approved scope.'})
