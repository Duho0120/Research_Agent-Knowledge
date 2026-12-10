from copy import deepcopy
import json
import pytest
from research_knowledge.citation_spans import prepare,resolve,catalog
from research_knowledge import source_policy as sp,trial_value as tv,experiment_plans as ep

E=[{'id':'E-1','text':'The original computa-\ntional cost remains unchanged. Ω is retained exactly.'},
   {'id':'E-2','text':'This unrelated second source must never replace the first source.'}]

@pytest.mark.parametrize('schema',[sp.SCHEMA,tv.SCHEMA,ep.PLAN_SCHEMA,ep.REVIEW_SCHEMA])
def test_wire_selection_leaves_canonical_contract_and_source_untouched(schema):
 before=deepcopy(schema);payload={'paper_evidence':deepcopy(E)};p0=deepcopy(payload)
 wire,p,rows=prepare(schema,payload,E)
 assert schema==before and payload==p0
 assert 'source_span_id' in json.dumps(wire) and len(rows)==2
 assert p['citation_span_catalog'][0]['whole_source_text'] is True
 assert p['paper_evidence'][0]['text']==E[0]['text']
 assert all('source_sha256' not in row for row in p['citation_span_catalog'])
 assert wire['$defs']['CitationSpanId']['enum']==list(rows)

def test_original_hyphenation_is_restored_with_traceable_offsets():
 rows=catalog(E);wire={'citations':[{'evidence_id':'E-1','source_span_id':'Q00001'}]}
 out,trace=resolve(wire,rows,E)
 assert out['citations'][0]['quote']==E[0]['text']
 assert 'computa-\ntional' in out['citations'][0]['quote']
 assert trace[0]['start']==0 and trace[0]['end']==len(E[0]['text'])
 assert 'quote' not in wire['citations'][0]

@pytest.mark.parametrize('bad',[
 {'evidence_id':'E-2','source_span_id':'Q00001'},
 {'evidence_id':'E-1','source_span_id':'invented'},
 {'evidence_id':'E-1','quote':'Original computational cost, repaired by the model'},
 {'evidence_id':'E-1','source_span_id':'Q00001','quote':'injected extra text'},
 {'evidence_id':'E-1','source_span_id':None}])
def test_never_repairs_or_accepts_unknown_or_mismatched_references(bad):
 with pytest.raises(ValueError):resolve({'citations':[bad]},catalog(E),E)

def test_changed_text_or_catalog_offsets_block_resolution():
 rows=catalog(E);changed=deepcopy(E);changed[0]['text']+=' Tampered'
 wire={'evidence_id':'E-1','source_span_id':'Q00001'}
 with pytest.raises(ValueError,match='source changed'):resolve(wire,rows,changed)
 rows['Q00001']['end']-=1
 with pytest.raises(ValueError,match='source changed'):resolve(wire,rows,E)

def test_source_blocks_never_cross_evidence_boundaries():
 rows=catalog([{'id':'E-long','text':('A sentence with a factual observation. '*30)+'computa-\ntional end.'}])
 original=('A sentence with a factual observation. '*30)+'computa-\ntional end.'
 assert len(rows)>1
 for row in rows.values():assert row['quote']==original[row['start']:row['end']]

def test_wire_output_and_local_resolution_remain_distinct(store,seeded):
 from research_knowledge.approval import decide
 p,e,_=seeded;packet=sp.prepare(store,p['id']);req=sp.request_check(store,packet['id'],model='test-model')
 decide(store,req['id'],approve=True,note='offline fixture')
 class Fake:
  model='test-model';last_metadata={};last_usage={}
  def json_call(self,**kw):
   payload=json.loads(kw['content'][0]['text'])
   row=payload['citation_span_catalog'][0]
   output=deepcopy(store.all('paper_source_assessment')[0]['output'])
   output['citations']=[{'evidence_id':row['evidence_id'],'source_span_id':row['source_span_id']}]
   return output,{'input_tokens':1,'output_tokens':1,'total_tokens':2}
 result=sp.run_check(store,packet['id'],request_id=req['id'],provider=Fake())
 task=store.get('task',result['task_id'])
 raw=store.get('provider_output',task['candidate_output_id'])['content']
 assert 'source_span_id' in raw['citations'][0] and 'quote' not in raw['citations'][0]
 assert 'quote' in task['output']['citations'][0]
 trace=store.get('citation_resolution',task['citation_resolution_id'])
 assert trace['output']==task['output'] and not trace['planning_eligible']
