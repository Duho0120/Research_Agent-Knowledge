"""User-approved second attempt and immutable efficiency baseline; no automatic retry."""
from pathlib import Path
from decimal import Decimal
import json
from research_knowledge.store import Store,dump,uid,now,digest
from research_knowledge.insights import signature
from research_knowledge import reading_context as rc
from research_knowledge.paper_budget import PaperBudget,PolicyProvider,settings
from research_knowledge.analysis import OpenAIProvider
from research_knowledge.local_app import load_local_app_settings
from run_counted_context import CountedProvider,params
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'output/comprehension-flow-20261101';TARGET=OUT/'approved-retry-4000'

class RetryProvider(CountedProvider):
 def preflight(self,**kw):
  if signature(params(self.model,kw))!=self.proof['request_sha256']:raise ValueError('Input differs from exact count')
  if self.max_output_tokens!=4000:raise ValueError('Approved retry output cap is 4000')
  return PolicyProvider.preflight(self,**kw)

def main():
 TARGET.mkdir(exist_ok=True)
 if (TARGET/'attempt.json').exists():raise ValueError('Approved retry already attempted; never repeat automatically')
 s=Store(ROOT/'output/auto-search-flow-20261101/store');proof=json.loads((OUT/'server-token-count.json').read_text(encoding='utf-8'))
 packet=rc.check_context_packet(s,proof['packet_id']);b=PaperBudget(packet['operation_id'])
 settings0=load_local_app_settings(Path.home()/'ResearchAgent',credential_source='environment');assert settings0.model=='gpt-5.5'
 p=RetryProvider(OpenAIProvider(settings0.model,api_key=settings0.api_key,max_output_tokens=4000),b,proof)
 ex={'id':'EX-context-4000-'+packet['id'],'operation_id':b.key,'day_kst':b.day(),'status':'approved','stage':'paper_context_mapping',
  'max_calls':1,'per_request_krw':1300,'max_additional_krw':'514.13','request_sha256':proof['request_sha256'],
  'user_instruction':'사용자: 한도를 더 늘려서 진행해보고 꼭 기록해놔. 앞서 제안한 총1300원·출력4000·추가1회 범위 승인.', 'created_at':now()}
 if any(x['id']==ex['id'] for x in b.ledger.all('paper_budget_exception')):raise ValueError('Exception exists; inspect rather than repeat')
 b.ledger.put('paper_budget_exception',ex)
 quote=rc.quote_call(s,packet['id'],kind='reading_context_packet',provider=p)
 (TARGET/'preflight.json').write_text(dump(quote),encoding='utf-8')
 if quote['status']!='within_budget':raise ValueError('No paid call permitted by current shared budget')
 cp,payload,schema,instructions,images,es=rc.specification(s,packet['id'],'reading_context_packet')
 request_params=params(p.model,{'instructions':instructions,'content':[{'type':'input_text','text':dump(payload)}],'schema':schema,'name':'paper_context_mapping'})
 assert signature(request_params)==proof['request_sha256'] and not images
 (TARGET/'input-snapshot.json').write_text(dump(request_params),encoding='utf-8')
 req=rc.request_reading(s,packet['id'],kind='reading_context_packet',origin='user',intent=ex['user_instruction'])
 before={x['id'] for x in b.report()['calls']}
 (TARGET/'attempt.json').write_text(dump({'status':'started','request_id':req['id'],'packet_id':packet['id'],'exception_id':ex['id'],'started_at':now()}),encoding='utf-8')
 result=rc.run_reading(s,packet['id'],kind='reading_context_packet',request_id=req['id'],provider=p)
 task=s.get('task',result['task_id']);usage=s.get('usage',task['usage_id']);spend=next(x for x in b.report()['calls'] if x['id'] not in before)
 outcome={'record':result,'task':task,'usage':usage,'spend':spend,'budget':b.report(),'exception':ex,'input_count_proof':proof}
 (TARGET/'result.json').write_text(dump(outcome),encoding='utf-8')
 (TARGET/'analysis.ko.md').write_text(rc.markdown(s,'paper_context',result['id']),encoding='utf-8')
 (TARGET/'attempt.json').write_text(dump({'status':result['status'],'request_id':req['id'],'record_id':result['id'],'finished_at':now()}),encoding='utf-8')
 tokens=usage['usage'];cold=(Decimal(tokens['input_tokens'])*Decimal('0.000005')+Decimal(tokens['output_tokens'])*Decimal('0.00003'))*Decimal('2000')
 baseline={'id':'BL-'+uid('reading'),'created_at':now(),'baseline_version':1,'operation_id':b.key,'task_id':task['id'],'request_id':req['id'],
  'record_id':result['id'],'paper_id':packet['paper_id'],'paper_sha256':s.get('paper',packet['paper_id'])['sha256'],
  'input_snapshot_sha256':proof['request_sha256'],'context_packet_sha256':packet['record_sha256'],'coverage':packet['coverage'],
  'model_requested':p.model,'model_response':usage.get('response_model'),'service_tier':usage.get('service_tier'),
  'settings':{'max_output_tokens':4000,'reasoning_effort':'provider_default_not_explicitly_set','streaming':True,'images':0,'sdk_retries':0},
  'token_usage':tokens,'duration_seconds':usage['duration_seconds'],'actual_usage_based_estimated_krw':spend['actual_krw'],
  'cold_uncached_normalized_krw':str(cold),'krw_per_usd_assumption':2000,'price_snapshot':usage['cost'].get('price_snapshot'),
  'status':result['status'],'context_assessment':(result.get('output') or {}).get('assessment'),
  'quality':{'structural_and_exact_citation_checks_passed':result['status']=='context_mapped_unverified','semantic_human_review':'pending',
   'proofs_reproduced':False,'experiment_effect_measured':False},
  'prior_failed_attempts':[{'input_tokens':27349,'output_tokens':1800,'reasoning_tokens':516,'estimated_krw':'381.49','status':'incomplete'}],
  'workflow_spend_including_search_and_failures_krw':b.report()['request_committed_krw'],
  'comparison_rules':['Use the same paper hash, question/context, source coverage and quality requirements for a matched comparison.',
   'Separate prompt-cache savings from fewer input/output/reasoning tokens; compare uncached-normalized costs as well.',
   'Compare completed quality-accepted calls; report failures/retries separately and include them in workflow totals.',
   'Do not count missing measurements as zero. Recompute both runs with a common price/FX snapshot when comparing.',
   'Changing output cap, model, reasoning level or source coverage is a confound; record it and assess quality.'],
  'code_sha256':{name:digest((ROOT/name).read_bytes()) for name in ['src/research_knowledge/reading_context.py','src/research_knowledge/analysis.py','src/research_knowledge/transport.py','scripts/retry_context_baseline.py']}}
 (TARGET/'efficiency-baseline-v1.json').write_text(dump(baseline),encoding='utf-8')
 registry=ROOT/'data/benchmarks/paper-reading';registry.mkdir(parents=True,exist_ok=True)
 with (registry/'baseline-events.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(baseline,ensure_ascii=False)+'\n')
 print(dump({'status':result['status'],'assessment':baseline['context_assessment'],'record_id':result['id'],'usage':tokens,
  'estimated_krw':spend['actual_krw'],'cold_normalized_krw':str(cold),'seconds':usage['duration_seconds'],'request_total_krw':b.report()['request_committed_krw']}),flush=True)
if __name__=='__main__':main()
