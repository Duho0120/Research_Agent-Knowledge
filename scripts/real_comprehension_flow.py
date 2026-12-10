"""Same-operation public paper reading validation; never expands the 700-KRW cap."""
from pathlib import Path
import argparse,json
from research_knowledge.store import Store,dump
from research_knowledge import reading_context as rc
from research_knowledge.paper_budget import PaperBudget,PolicyProvider
from research_knowledge.local_app import load_local_app_settings
from research_knowledge.analysis import OpenAIProvider
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'output/comprehension-flow-20261101'
SOURCE=ROOT/'output/auto-search-flow-20261101/store'

def main():
 parser=argparse.ArgumentParser();parser.add_argument('stage',choices=['prepare','overview']);args=parser.parse_args()
 OUT.mkdir(exist_ok=True,parents=True);s=Store(SOURCE);w=s.all('search_workflow')[0];p=s.get('search_query_packet',w['packet_id']);pid=w['handoffs'][0]['paper_id']
 b=PaperBudget(w['operation_id']);settings=load_local_app_settings(Path.home()/'ResearchAgent',credential_source='environment')
 if settings.model!='gpt-5.5':raise ValueError('Unexpected local model')
 provider=PolicyProvider(OpenAIProvider(settings.model,api_key=settings.api_key,max_output_tokens=2400),b,max_input_bytes=90000)
 if args.stage=='prepare':
  if (OUT/'step1-prepare.json').exists():raise ValueError('Already prepared; no silent packet replacement')
  c={'project_id':p['project_id'],'round_id':'public-reading-r1','experiment_id':'public-hypothetical-citation-evaluation',
   'question':p['question'],'objective':'Find a defensible evaluation idea for citation support','problem':'A citation may exist without supporting its answer claim',
   'constraints':['Public hypothetical scenario, no private experiment data','No training or integration','No actual experiment outcomes supplied'],
   'experiment_spec':{'metric':'citation_support_precision'},'baseline':'Presence-only citation check (hypothetical comparison)','active_axis':'citation evaluation reliability',
   'context_type':'public_hypothetical_not_real_runtime'}
  cp=rc.prepare_context(s,paper_id=pid,context=c,operation_id=w['operation_id'])
  q=rc.quote_call(s,cp['id'],kind='reading_context_packet',provider=provider)
  result={'packet_id':cp['id'],'context':c,'quote':q,'paper_id':pid,'coverage':cp['coverage'],'source':'Existing public automatic acquisition; same request budget'}
  (OUT/'step1-prepare.json').write_text(dump(result),encoding='utf-8');print(dump(result),flush=True)
 else:
  prepared=json.loads((OUT/'step1-prepare.json').read_text(encoding='utf-8'));key=prepared['packet_id']
  q=rc.quote_call(s,key,kind='reading_context_packet',provider=provider)
  if q['status']!='within_budget':
   (OUT/'step1-budget-hold.json').write_text(dump(q),encoding='utf-8');print(dump(q));return
  req=rc.request_reading(s,key,kind='reading_context_packet',origin='user',intent='사용자: 각 단계 구현·검증 진행. 기존 700원 요청 한도 유지. 공개 논문과 가상 맥락만 처리.')
  r=rc.run_reading(s,key,kind='reading_context_packet',request_id=req['id'],provider=provider)
  (OUT/'step1-overview.json').write_text(dump({'record':r,'budget':b.report()}),encoding='utf-8')
  (OUT/'step1-overview.ko.md').write_text(rc.markdown(s,'paper_context',r['id']),encoding='utf-8')
  print(dump({'status':r['status'],'assessment':(r.get('output') or {}).get('assessment'),'record_id':r['id'],'budget':b.report()['request_committed_krw']}),flush=True)
if __name__=='__main__':main()
