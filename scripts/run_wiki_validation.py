"""Execute exactly the newly approved wiki proposal request; never apply it."""
from pathlib import Path
import sys,json
from research_knowledge.store import Store,dump,digest,now
from research_knowledge import llm_wiki as lw
from research_knowledge.approval import decide
from research_knowledge.analysis import OpenAIProvider
from research_knowledge.local_app import load_local_app_settings
from research_knowledge.validation_budget import BoundedProvider
from research_knowledge.telemetry import usage_report,report_markdown

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'output/llm-wiki-20261031';RUN=OUT/'paid-validation'


def main():
 for stream in (sys.stdout,sys.stderr):
  if getattr(stream,'reconfigure',None):stream.reconfigure(encoding='utf-8')
 p=json.loads((OUT/'prepared.json').read_text(encoding='utf-8'));store=Store(OUT/'store');packet=lw.check_packet(store,p['packet_id']);req=store.get('request',p['request_id'])
 if packet['record_sha256']!=p['packet_sha256'] or req['status']!='pending' or req['usage']['calls']!=0:raise ValueError('Frozen prepared scope or pending request changed')
 if (RUN/'started.json').exists():raise ValueError('An attempt already started; no retries')
 settings=load_local_app_settings(Path.home()/'ResearchAgent',credential_source='environment')
 if settings.model!='gpt-5.5' or p['max_calls']!=1 or p['max_output_tokens']!=4000 or p['max_input_utf8_bytes']!=60000:raise ValueError('Approved model/budget changed')
 RUN.mkdir(parents=True,exist_ok=True)
 receipt={'direct_user_response':'해당 범위의 유료 검증 1회 승인','recorded_at':now(),'prepared_manifest_sha256':digest((OUT/'prepared.json').read_bytes()),
   'packet_sha256':packet['record_sha256'],'scope':p['scope'],'max_calls':1,'max_output_tokens':4000,'max_input_utf8_bytes':60000,
   'automatic_retry':False,'images':0,'automatic_apply':False,'training':False,'submission':False,'original_integration':False}
 (RUN/'approval-receipt.json').write_text(dump(receipt),encoding='utf-8')
 code=['src/research_knowledge/llm_wiki.py','src/research_knowledge/tasks.py','src/research_knowledge/analysis.py','src/research_knowledge/validation_budget.py','scripts/run_wiki_validation.py']
 (RUN/'code-hashes.json').write_text(dump({f:digest((ROOT/f).read_bytes()) for f in code}),encoding='utf-8')
 before={kind:store.all(kind) for kind in ('wiki_head','wiki_revision','wiki_log')}
 (RUN/'before.json').write_text(dump(before),encoding='utf-8')
 class FrozenInput(BoundedProvider):
  def preflight(self,**kwargs):
   size=super().preflight(**kwargs)
   (RUN/'request-payload.json').write_text(dump(kwargs),encoding='utf-8')
   (RUN/'input-size.json').write_text(dump({'serialized_input_utf8_bytes':size,'limit_utf8_bytes':60000,'not_a_token_estimate':True}),encoding='utf-8')
   return size
 provider=FrozenInput(OpenAIProvider(settings.model,api_key=settings.api_key,max_output_tokens=4000),max_input_bytes=60000)
 (RUN/'started.json').write_text(dump({'at':now(),'request_id':req['id'],'automatic_apply':False}),encoding='utf-8')
 try:
  decide(store,req['id'],approve=True,note='User explicitly approved this exact new wiki input transfer and one paid gpt-5.5 proposal; no automatic apply')
  change=lw.generate(store,packet['id'],request_id=req['id'],provider=provider)
  (RUN/'change.json').write_text(dump(change),encoding='utf-8')
  print(dump({'status':change['status'],'change_id':change['id'],'origin':change['origin']}),flush=True)
 finally:
  usage=usage_report(store,request_id=req['id']);unchanged=all(store.all(kind)==records for kind,records in before.items())
  (RUN/'usage.json').write_text(dump(usage),encoding='utf-8');(RUN/'usage.ko.md').write_text(report_markdown(usage),encoding='utf-8')
  (RUN/'finished.json').write_text(dump({'at':now(),'provider_calls':usage['provider_calls'],'wiki_pages_revisions_log_unchanged':unchanged,'automatic_apply':False,'training_runs':0,'submissions':0,'original_integration':False}),encoding='utf-8')
  print(dump({'calls':usage['provider_calls'],'tokens':usage['tokens']['total_tokens'],'estimated_usd':usage['cost']['estimated_usd'],'client_seconds':usage['provider_duration_seconds'],'wiki_unchanged':unchanged}),flush=True)
 return 0


if __name__=='__main__':raise SystemExit(main())
