"""Explicit paid embeddings, cached locally; freshness rechecked before hybrid retrieval."""
from math import sqrt,isfinite
from time import perf_counter
from decimal import Decimal
from .store import digest,dump,uid,now
from .round_memory import index_project,search_memory
MODEL='text-embedding-3-small'
def chunks(text,max_bytes=4000):
 rows=[];current='';size=0
 for ch in text:
  b=len(ch.encode())
  if size+b>max_bytes:rows.append(current);current='';size=0
  current+=ch;size+=b
 if current:rows.append(current)
 return rows
def embed(store,texts,*,client,budget):
 keys=[digest((MODEL+'\0'+t).encode()) for t in texts];cache={r['id']:r for r in store.all('embedding')};missing=list(dict.fromkeys(k for k in keys if k not in cache))
 if missing:
  inputs=[texts[keys.index(k)] for k in missing]
  if any(len(t.encode())>8000 for t in inputs) or sum(len(t.encode()) for t in inputs)>240000:raise ValueError('Embedding batch input exceeds explicit byte limits')
  reservation=budget.reserve(Decimal(sum(len(t.encode()) for t in inputs)+4096)*Decimal('0.00000002'),'semantic_embedding')
  start=perf_counter();cost=None;usage=None
  try:
   response=client.embeddings.create(model=MODEL,input=inputs,encoding_format='float')
   usage=response.usage.model_dump();tokens=usage.get('total_tokens');cost=Decimal(tokens)*Decimal('0.00000002') if isinstance(tokens,int) else None
   if response.model!=MODEL:cost=None;raise ValueError('Unexpected embedding model')
   if len(response.data)!=len(inputs) or {item.index for item in response.data}!=set(range(len(inputs))):raise ValueError('Embedding output count/index mismatch')
   for item in response.data:
    vector=item.embedding
    if not vector or any(not isfinite(x) for x in vector):raise ValueError('Invalid embedding vector')
    k=missing[item.index];r={'id':k,'model':MODEL,'vector':vector,'created_at':now()};store.put('embedding',r);cache[k]=r
  finally:budget.settle(reservation,cost,usage,perf_counter()-start)
 return [cache[k]['vector'] for k in keys]
def cosine(a,b):
 if len(a)!=len(b):raise ValueError('Embedding dimension mismatch')
 den=sqrt(sum(x*x for x in a)*sum(x*x for x in b));return sum(x*y for x,y in zip(a,b))/den if den else 0

def hybrid_search(store,project,query,*,client,budget,limit=8,source_kinds=None):
 if not query.strip():raise ValueError('Explicit semantic question required')
 index_project(store,project);cards=[c for c in store.all('memory_card') if c['project_id']==project and (source_kinds is None or c['source_kind'] in source_kinds)]
 if not cards:return []
 fragments=[(c,t) for c in cards for t in chunks(c['text'])]
 vectors=embed(store,[t for c,t in fragments]+[query],client=client,budget=budget);scores={}
 for (c,t),v in zip(fragments,vectors[:-1]):scores[c['id']]=max(scores.get(c['id'],-1),cosine(v,vectors[-1]))
 semantic=sorted(cards,key=lambda c:scores[c['id']],reverse=True);lexical=search_memory(store,project,query,limit=50);rrf={}
 for ranking in (semantic,lexical):
  for rank,c in enumerate(ranking):rrf[c['id']]=rrf.get(c['id'],0)+1/(61+rank)
 selected=sorted(cards,key=lambda c:rrf[c['id']],reverse=True)[:limit]
 # Inputs may have changed while paid embedding ran. Never return a stale snapshot.
 index_project(store,project);live={c['id']:c for c in store.all('memory_card') if c['project_id']==project}
 if any(c['id'] not in live or live[c['id']]['source_revision']!=c['source_revision'] for c in cards):raise ValueError('Sources changed during semantic search; refresh')
 return [dict(c,semantic_score=scores[c['id']],hybrid_score=rrf[c['id']],retrieval_method='embedding cosine + lexical reciprocal rank fusion') for c in selected]

def prepare_semantic_context(store,project,round_id,question,constraints,*,client,budget,source_kinds=None):
 from .round_memory import prepare_round_context
 hits=hybrid_search(store,project,question,client=client,budget=budget,source_kinds=source_kinds)
 rc=prepare_round_context(store,project_id=project,round_id=round_id,question=question,constraints=constraints)
 rc['hits']=hits;rc['retrieval_state']='found' if hits else 'no_matching_knowledge'
 rc['retrieval_method']='text-embedding-3-small cosine + scoped FTS5 reciprocal rank fusion'
 evidence_ids={eid for c in hits for eid in c['evidence_ids']}
 rc['supporting_evidence']=[store.get('evidence',eid) for eid in sorted(evidence_ids)]
 rc['source_references'] += [{'card_id':c['id'],'source_kind':c['source_kind'],'source_id':c['source_id'],'revision':c['source_revision'],'source_round':c['source_round']} for c in hits]
 rc['embedding_calls_are_recorded_in_shared_budget']=True
 rc['new_provider_calls']=None  # generator calls remain zero; embeddings measured in spend ledger
 rc['generation_performed']=False
 return store.put('round_context',rc)
