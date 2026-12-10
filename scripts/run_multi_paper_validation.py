"""Default local preview. Execute exactly the separately approved four-paper scope."""
from pathlib import Path
import argparse,json
from research_knowledge.store import Store,dump,digest,now
from research_knowledge.synthesis import check_corpus,synthesize,review_synthesis,source_payload
from research_knowledge.approval import decide
from research_knowledge.analysis import OpenAIProvider
from research_knowledge.local_app import load_local_app_settings
from research_knowledge.telemetry import usage_report,report_markdown
from research_knowledge.round_memory import prepare_round_context,round_context_markdown
from research_knowledge.wiki import export_wiki


def main():
    root=Path(__file__).resolve().parents[1];out=root/'output/multi-paper-20261030'
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--receipt',type=Path);args=parser.parse_args()
    store=Store(root/'data/multi-paper-20261030/store');prepared=json.loads((out/'prepared-corpus.json').read_text(encoding='utf-8'))
    c=check_corpus(store,prepared['id']);pending=json.loads((out/'pending-request.json').read_text(encoding='utf-8'));req=store.get('request',pending['id'])
    scope={'provider':'OpenAI','model':'gpt-5.5','max_calls':2,'images':0,'corpus_id':c['id'],'manifest_sha256':c['manifest_sha256'],
           'external_payload':'Selected overview, method, evaluation and limits passages of four public papers plus paper-feature evaluation context',
           'automatic_retry':False,'training':False,'original_integration':False}
    if args.receipt is None:
        print(dump({'mode':'preview_no_network','scope':scope,'request_id':req['id'],'request_status':req['status'],'usage':req['usage']}));return
    receipt=json.loads(args.receipt.read_text(encoding='utf-8'))
    if receipt.get('direct_user_response')!='4편 근거 전송·유료 검증 최대 2회 승인' or receipt.get('scope')!=scope or receipt.get('request_id')!=req['id']:
        raise SystemExit('Explicit scoped human approval receipt required')
    if (out/'execution-started.json').exists() or req['status']!='pending' or req['usage']['calls']!=0:raise SystemExit('Already attempted or scope not pending; no automatic retry')
    settings=load_local_app_settings(Path.home()/'ResearchAgent',credential_source='environment')
    if settings.model!='gpt-5.5':raise SystemExit('High-cost policy changed')
    originals=json.loads((root/'output/bike-critique-recheck-20261027/final-isolation.json').read_text(encoding='utf-8'))['current_sha256']
    before={p:digest(Path(p).read_bytes()) for p in originals}
    (out/'execution-started.json').write_text(dump({'started_at':now(),'approval':receipt,'scope':scope}),encoding='utf-8')
    decide(store,req['id'],approve=True,note='Explicit human approval: '+receipt['direct_user_response'])
    try:
        provider=OpenAIProvider(settings.model,api_key=settings.api_key)
        record=synthesize(store,c['id'],request_id=req['id'],provider=provider)
        (out/'synthesis.json').write_text(dump(record),encoding='utf-8')
        print(dump({'stage':'synthesis','status':record['status'],'output':record.get('output')}),flush=True)
        if record['status']=='draft_synthesis':
            record=review_synthesis(store,record['id'],request_id=req['id'],provider=provider)
            (out/'reviewed-synthesis.json').write_text(dump(record),encoding='utf-8')
            print(dump({'stage':'review','status':record['status'],'output':record.get('review_output')}),flush=True)
        if record['status'] in {'reviewed_synthesis','no_transfer','insufficient_evidence'}:
            pack=prepare_round_context(store,project_id=c['project_id'],round_id='after-multi-paper-validation',question='experiment idea source support limitations reading evidence',constraints=['Reference only, no experiment permission'])
            (out/'next-round-context.json').write_text(dump(pack),encoding='utf-8');(out/'next-round-context.ko.md').write_text(round_context_markdown(pack),encoding='utf-8')
            (out/'retrieval-check.json').write_text(dump({'source_present':any(card['source_id']==record['id'] for card in pack['hits']+pack['project_cautions'])}),encoding='utf-8')
    finally:
        usage=usage_report(store,request_id=req['id'])
        (out/'usage.json').write_text(dump(usage),encoding='utf-8');(out/'usage.ko.md').write_text(report_markdown(usage),encoding='utf-8')
        after={p:digest(Path(p).read_bytes()) for p in before}
        (out/'paid-isolation.json').write_text(dump({'checked_at':now(),'files_checked':len(before),'unchanged':before==after,'training_runs':0,'submissions':0}),encoding='utf-8')
        export_wiki(store,root/'vault-multi-paper-20261030')
        print(dump({'calls':usage['provider_calls'],'tokens':usage['tokens'],'cost':usage['cost'],'original_files_unchanged':before==after}),flush=True)

if __name__=='__main__':main()