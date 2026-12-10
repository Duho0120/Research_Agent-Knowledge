"""One additional public-only validation, gated by its explicit new approval."""
from pathlib import Path
import argparse,json
from research_knowledge.store import Store,dump
from research_knowledge import llm_wiki as lw
from research_knowledge.local_app import load_local_app_settings
from research_knowledge.analysis import OpenAIProvider
from research_knowledge.spending import Budget,BudgetedLLM
OUT=Path(__file__).resolve().parents[1]/'output/six-stages-20261101'
def main():
 p=argparse.ArgumentParser();p.add_argument('--approval',required=True);args=p.parse_args()
 if args.approval!='공유 $2 내 공개 ALCE 추가 검증 1회 승인':raise ValueError('Explicit additional public-call approval required')
 if (OUT/'citation-recheck-started.json').exists():raise ValueError('Already attempted; no automatic retry')
 store=Store(OUT/'store');failed=json.loads((OUT/'citation-change.json').read_text(encoding='utf-8'));old=lw.check_packet(store,failed['packet_id'])
 packet=lw.prepare(store,project_id=old['project_id'],topic=old['topic'],question=old['question'],sources=old['source_refs'],related_pages=old['related_page_ids'])
 request=lw.request_update(store,packet['id'],model='gpt-5.5',origin='user',intent=args.approval)
 settings=load_local_app_settings(Path.home()/'ResearchAgent',credential_source='environment')
 if settings.model!='gpt-5.5':raise ValueError('Model changed')
 budget=Budget(store);(OUT/'citation-recheck-started.json').write_text(dump({'approval':args.approval,'packet_id':packet['id'],'request_id':request['id'],'shared_usd_limit':'2.00'}),encoding='utf-8')
 try:
  c=lw.generate(store,packet['id'],request_id=request['id'],provider=BudgetedLLM(OpenAIProvider('gpt-5.5',api_key=settings.api_key,max_output_tokens=4000),budget))
  (OUT/'citation-recheck-change.json').write_text(dump(c),encoding='utf-8');print(dump(c),flush=True)
 finally:(OUT/'budget.json').write_text(dump(budget.report()),encoding='utf-8')
if __name__=='__main__':main()
