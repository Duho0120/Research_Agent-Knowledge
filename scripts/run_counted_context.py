"""Single exact-count-bound public reading validation. Does not alter runtime policy."""
from pathlib import Path
from decimal import Decimal
import json,argparse
from research_knowledge import reading_context as rc
from research_knowledge.store import Store,dump
from research_knowledge.insights import signature
from research_knowledge.paper_budget import PaperBudget,PolicyProvider
from research_knowledge.analysis import OpenAIProvider
from research_knowledge.local_app import load_local_app_settings
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'output/comprehension-flow-20261101'

def params(model,kw):
 return {'model':model,'instructions':kw['instructions'],'input':[{'role':'user','content':kw['content']}],
  'text':{'format':{'type':'json_schema','name':kw['name'],'schema':kw['schema'],'strict':True}}}

class CountedProvider(PolicyProvider):
 def __init__(self,provider,budget,proof):
  if proof['status']!='completed' or type(proof['result']['input_tokens'])!=int or proof['result']['input_tokens']<=0:raise ValueError('Completed server count required')
  super().__init__(provider,budget,max_input_bytes=110000);self.proof=proof
 def maximum(self,size):
  return Decimal(self.proof['result']['input_tokens']+64)*Decimal('0.000005')+Decimal(self.provider.max_output_tokens)*Decimal('0.00003')
 def preflight(self,**kw):
  if signature(params(self.model,kw))!=self.proof['request_sha256']:raise ValueError('Payload differs from exact server count')
  if self.max_output_tokens!=1800:raise ValueError('This validation is limited to 1800 output tokens')
  return super().preflight(**kw)


def main():
 parser=argparse.ArgumentParser();parser.add_argument('--run',action='store_true');args=parser.parse_args()
 proof=json.loads((OUT/'server-token-count.json').read_text(encoding='utf-8'));s=Store(ROOT/'output/auto-search-flow-20261101/store')
 packet=rc.check_context_packet(s,proof['packet_id']);budget=PaperBudget(packet['operation_id'])
 settings=load_local_app_settings(Path.home()/'ResearchAgent',credential_source='environment')
 if settings.model!='gpt-5.5':raise ValueError('Preserve authorized high-cost model')
 provider=CountedProvider(OpenAIProvider(settings.model,api_key=settings.api_key,max_output_tokens=1800),budget,proof)
 quote=rc.quote_call(s,packet['id'],kind='reading_context_packet',provider=provider)
 (OUT/'counted-context-preflight.json').write_text(dump(quote),encoding='utf-8')
 # Negative checks use the same preflight but never invoke inference.
 p,payload,schema,instructions,images,es=rc.specification(s,packet['id'],'reading_context_packet')
 kw={'instructions':instructions,'content':[{'type':'input_text','text':dump(payload)}],'schema':schema,'name':'paper_context_mapping'}
 provider.preflight(**kw)
 changed={**kw,'instructions':instructions+' changed'}
 try:provider.preflight(**changed)
 except ValueError:pass
 else:raise AssertionError('Changed payload must not reuse token count')
 if not args.run:
  print(dump({'status':quote['status'],'maximum_krw':quote['maximum_reserved_krw'],'remaining_request_krw':quote['remaining_request_krw'],'payload_binding_check':'passed','inference_calls':0}));return
 marker=OUT/'counted-context-attempt.json'
 if marker.exists() or any(t['stage']=='paper_context_mapping' for t in s.all('task')):raise ValueError('Reading already attempted; no retry')
 if quote['status']!='within_budget':raise ValueError('Shared budget does not permit inference')
 req=rc.request_reading(s,packet['id'],kind='reading_context_packet',origin='user',intent='사용자: gpt-5.5 전체 맥락 분석 1회 진행. 공개 전체 본문·가상 맥락, 동일 작업 700원 및 일 5000원 한도 유지. 출력 상한 추론 포함 1800, 자동 재시도 없음.')
 marker.write_text(dump({'request_id':req['id'],'packet_id':packet['id'],'status':'started'}),encoding='utf-8')
 r=rc.run_reading(s,packet['id'],kind='reading_context_packet',request_id=req['id'],provider=provider)
 result={'record':r,'budget':budget.report(),'input_token_count_proof':proof,'output_cap':1800,'original_agent_connected':False,'experiment_executed':False}
 (OUT/'step1-overview.json').write_text(dump(result),encoding='utf-8')
 (OUT/'step1-overview.ko.md').write_text(rc.markdown(s,'paper_context',r['id']),encoding='utf-8')
 marker.write_text(dump({'request_id':req['id'],'record_id':r['id'],'status':r['status']}),encoding='utf-8')
 task=s.get('task',r['task_id']);call=next(c for c in budget.report()['calls'] if c['stage']=='paper_context_mapping')
 print(dump({'status':r['status'],'assessment':(r.get('output') or {}).get('assessment'),'record_id':r['id'],'task_error':task.get('failure_diagnostic'),
  'actual_krw':call['actual_krw'],'usage':call.get('usage'),'seconds':call.get('duration_seconds'),'request_total_krw':budget.report()['request_committed_krw']}),flush=True)
if __name__=='__main__':main()
