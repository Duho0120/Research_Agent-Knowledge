"""Frozen, at-most-two paid calls for a domain-neutral plan/critique contract."""
from pathlib import Path
from copy import deepcopy
import argparse,ast,json,sqlite3,shutil,sys
from research_knowledge.store import Store,dump,digest,now
from research_knowledge.insights import prepare_insight,current_sources,check_bundle,model_source_evidence
from research_knowledge import experiment_plans as ep
from research_knowledge.validation_budget import check_budget,BoundedProvider
from research_knowledge.telemetry import usage_report,report_markdown

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'output/bike-experiment-plan-20261031'
PAID='좋아 진행해보자 고비용 LLM 호출도 해도돼'
PRIVATE='Bike 파생 실험 정보 외부 전송·유료 검토 최대 2회 승인'


def prepare():
 if (OUT/'prepared.json').exists():raise ValueError('Frozen scope already exists')
 OUT.mkdir(parents=True,exist_ok=True);store=Store(OUT/'store')
 old=ROOT/'output/domain-audit-bike-20261031/bike-plan-after-preflight'
 original=json.loads((old/'prepared.json').read_text(encoding='utf-8'));path=old/'store/knowledge.sqlite3';before=digest(path.read_bytes())
 with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as db:
  original_bundle=json.loads(db.execute("SELECT payload FROM records WHERE kind='insight_bundle' AND id=?",(original['bundle_id'],)).fetchone()[0])
  pid=original_bundle['paper_id'];paper=json.loads(db.execute("SELECT payload FROM records WHERE kind='paper' AND id=?",(pid,)).fetchone()[0])
  evidence=[json.loads(r[0]) for r in db.execute("SELECT payload FROM records WHERE kind='evidence'")]
 store.save_paper(paper,[e for e in evidence if e['paper_id']==pid])
 target=store.root/paper['original'];target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(old/'store'/paper['original'],target)
 original_context=deepcopy(original['context']);ctx=deepcopy(original_context)
 ctx.update(project_id='bike-observation-and-paper-plan',round_id='independent-plan-review',experiment_id='isolated-historical-plan',
   question='이 논문의 직접 적용 가능성과 기존 실험 기록이 동기를 주는 무가중치 대조군 후보를 구분해, 검토 가능한 조건부 실험 계획 또는 보류안을 작성하라.')
 observations=[{'id':'O-baseline','statement':'Historical baseline; current runtime is not refreshed','data':{'baseline':ctx['baseline'],'active_axis':ctx['active_axis'],'historical_axis':ctx['historical_axis'],'user_insights':ctx['user_insights']},
   'provenance':'saved historical context, not original runtime','verification':'historical_snapshot_not_current_state'},
  {'id':'O-submission','statement':'Prior local improvement did not improve submitted score; cause not established','data':ctx['previous_attempts'][0],
   'provenance':'saved prior experiment observation','verification':'historical_record_not_new_measurement'},
  {'id':'O-controlled-comparison','statement':'Prior paired comparison lacks unweighted control and candidate ranking varies across validation periods','data':ctx['previous_attempts'][1],
   'provenance':'completed independent historical audit AR-ca98178f325048d7','verification':'past_comparison_only_no_causal_or_hidden_test_improvement_claim'}]
 ctx.pop('previous_attempts')
 ctx['experiment_spec']['metric_direction']='minimize'
 ctx['constraints']=[x for x in ctx['constraints'] if 'no_transfer' not in x]
 ctx['constraints'] += ['논문 적용 판정과 관찰 기반 계획을 분리한다. 하나의 핵심 변경만 제안하며 보류·기존 유지도 유효하다.',
   '실제 실행 가능성을 주장하지 않는다. 데이터/기준 코드/정보 가용 시점/분할/집계/판정 기준과 실행 어댑터가 준비돼야 실행을 검토할 수 있다.']
 b=prepare_insight(store,paper_id=pid,context=ctx,evidence_ids=original_bundle['evidence_ids'])
 proposal_file=ROOT/'output/domain-audit-bike-20261031/next-plan-preparation.ko.md'
 proposals=[{'id':'P-author-control','description':proposal_file.read_text(encoding='utf-8'),'origin':'Codex local proposal, not paper content or independently reviewed evidence'}]
 packet=ep.prepare_packet(store,b['id'],observations=observations,proposal_options=proposals)
 req=ep.request_plan(store,packet['id'],kind='experiment_plan_packet',model='gpt-5.5')
 assert digest(path.read_bytes())==before
 es=current_sources(store,b)['evidence'];assert [e['page'] for e in es]==[4,5,16]
 # Deterministic local payload preview; no provider client or approval.
 payload={'experiment_context':b['context'],'reading_scope':b['reading_scope'],'paper_evidence':model_source_evidence(es),
   'recorded_observations':packet['observations'],'proposal_options':packet['proposal_options'],
   'proposal_rule':'Author-written proposals are options, not evidence or measured improvement.'}
 scope={'model':'gpt-5.5','max_inference_calls':2,'max_output_tokens_per_call':4000,'max_input_utf8_bytes_per_call':60000,
   'stop_before_next_call_at_reported_total_tokens':30000,'automatic_retry':False,'images':0,
   'external_data':'same public paper PDF4/5/16 and saved private Bike derived metrics/features/baseline/unknown-state flags, plus local author-written plan proposal; independent review sees generated draft and same evidence',
   'original_integration':False,'training':False,'submission':False,'search':False}
 p={'scope':scope,'packet_id':packet['id'],'packet_sha256':packet['record_sha256'],'request_id':req['id'],
   'bundle_id':b['id'],'selected_pages':[e['page'] for e in es],'payload_utf8_bytes_excluding_instruction_schema':len(dump(payload).encode()),
   'source_database_unchanged':True,'proposal_sha256':digest(proposal_file.read_bytes()),
   'observation_projection_verified':observations[1]['data']==original_context['previous_attempts'][0] and observations[2]['data']==original_context['previous_attempts'][1]}
 assert p['observation_projection_verified']
 p['manifest_sha256']=digest(dump(p).encode());(OUT/'prepared.json').write_text(dump(p),encoding='utf-8');(OUT/'plan-input.json').write_text(dump(payload),encoding='utf-8')
 return p


def verify_receipt(r,p):
 if r.get('direct_user_response')!=PAID or r.get('prior_private_transfer_approval')!=PRIVATE or r.get('scope')!=p['scope'] or r.get('manifest_sha256')!=p['manifest_sha256']:
  raise ValueError('Explicit current paid permission and existing scoped private-data consent must match this manifest')


def main(argv=None):
 # Paper quotes may include ligatures and mathematical symbols on Windows.
 for stream in (sys.stdout,sys.stderr):
  reconfigure=getattr(stream,"reconfigure",None)
  if reconfigure:reconfigure(encoding="utf-8")
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--prepare',action='store_true');parser.add_argument('--receipt',type=Path);args=parser.parse_args(argv)
 p=prepare() if args.prepare else json.loads((OUT/'prepared.json').read_text(encoding='utf-8'))
 if digest(dump({k:v for k,v in p.items() if k!='manifest_sha256'}).encode())!=p['manifest_sha256']:raise ValueError('Manifest changed')
 if args.receipt is None:print(dump({'mode':'preview_no_network',**p}));return 0
 receipt=json.loads(args.receipt.read_text(encoding='utf-8'));verify_receipt(receipt,p)
 if (OUT/'execution-started.json').exists():raise ValueError('Already attempted; no retry')
 store=Store(OUT/'store');packet,b=ep.check_packet(store,p['packet_id']);req=store.get('request',p['request_id'])
 if packet['record_sha256']!=p['packet_sha256'] or req['status']!='pending' or req['usage']['calls']!=0:raise ValueError('Prepared request changed')
 from research_knowledge.local_app import load_local_app_settings
 from research_knowledge.analysis import OpenAIProvider
 from research_knowledge.approval import decide
 settings=load_local_app_settings(Path.home()/'ResearchAgent',credential_source='environment')
 if settings.model!=p['scope']['model']:raise ValueError('High-cost model changed')
 (OUT/'execution-started.json').write_text(dump({'at':now(),'receipt':receipt}),encoding='utf-8')
 def flush():
  u=usage_report(store);(OUT/'usage.json').write_text(dump(u),encoding='utf-8');(OUT/'usage.ko.md').write_text(report_markdown(u),encoding='utf-8');return u
 def run(key,request_id):
  check_budget(store,max_calls=2,stop_after_tokens=30000)
  decide(store,request_id,approve=True,note='Explicit current paid plan permission plus prior private Bike transfer consent')
  provider=BoundedProvider(OpenAIProvider(settings.model,api_key=settings.api_key,max_output_tokens=4000),max_input_bytes=60000)
  return ep.run_plan(store,key,request_id=request_id,provider=provider)
 try:
  plan=run(packet['id'],req['id']);(OUT/'generated-plan.json').write_text(dump(plan),encoding='utf-8');u=flush()
  print(dump({'stage':'generation','status':plan['status'],'tokens':u['tokens']['total_tokens'],'estimated_usd':u['cost']['estimated_usd']}),flush=True)
  if plan['status']=='draft_for_independent_review':
   rp=ep.review_packet(store,plan['id']);(OUT/'review-input.json').write_text(dump(rp),encoding='utf-8')
   request=ep.request_plan(store,rp['id'],kind='experiment_plan_review_packet',model=settings.model)
   review=run(rp['id'],request['id']);(OUT/'independent-review.json').write_text(dump(review),encoding='utf-8');u=flush()
   print(dump({'stage':'independent_review','status':review['status'],'output':review.get('output'),'tokens':u['tokens']['total_tokens'],'estimated_usd':u['cost']['estimated_usd']}),flush=True)
 finally:
  u=flush();(OUT/'execution-finished.json').write_text(dump({'at':now(),'calls':u['provider_calls'],'execution_authority':False,'original_integration':False,'training_runs':0,'submissions':0}),encoding='utf-8')
 return 0


if __name__=='__main__':raise SystemExit(main())
