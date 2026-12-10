"""Prepared focused validation. Default is offline preview; execution requires human receipt."""
from pathlib import Path
import argparse,json
from research_knowledge.store import Store,dump,digest,now
from research_knowledge.insights import check_bundle,extract_insights,review_insights
from research_knowledge.approval import decide
from research_knowledge.analysis import OpenAIProvider
from research_knowledge.local_app import load_local_app_settings
from research_knowledge.telemetry import usage_report,report_markdown
from research_knowledge.round_memory import prepare_round_context,round_context_markdown,validate_round_context
from research_knowledge.wiki import export_wiki


def main():
    root=Path(__file__).resolve().parents[1];out=root/'output/insight-live-20261029'
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--receipt',type=Path);args=parser.parse_args()
    preview=json.loads((root/'output/insight-workflow-20261029/bike-reading-preview.json').read_text(encoding='utf-8'))
    store=Store(root/'data/insight-preview-20261029');bundle=check_bundle(store,preview['bundle_id']);req=store.get('request',preview['request']['id'])
    scope={'model':'gpt-5.5','max_calls':2,'images':0,'external_transfer':'Selected paper passages from PDF pages 4 and 16 plus historical Bike experiment context/state copy to OpenAI API','automatic_retry':False,'training':False,'integration':False}
    if args.receipt is None:
        print(dump(dict(scope,mode='preview_no_network',request_id=req['id'],request_status=req['status'],usage=req['usage'],bundle_id=bundle['id'])));return
    receipt=json.loads(args.receipt.read_text(encoding='utf-8'))
    if (receipt.get('direct_user_response')!='해당 전송·유료 호출 최대 2회 승인' or receipt.get('request_id')!=req['id']
        or receipt.get('bundle_id')!=bundle['id'] or receipt.get('scope')!=scope):raise SystemExit('Explicit scoped human approval receipt required')
    if (out/'execution-started.json').exists():raise SystemExit('Already attempted; no automatic retry')
    if req['status']!='pending' or req['usage']['calls']!=0 or bundle['visual_evidence_ids']:raise SystemExit('Untouched prepared pending scope required')
    settings=load_local_app_settings(Path.home()/'ResearchAgent',credential_source='environment')
    if settings.model!='gpt-5.5':raise SystemExit('High-cost model policy changed')
    originals=json.loads((root/'output/bike-critique-recheck-20261027/final-isolation.json').read_text(encoding='utf-8'))['current_sha256']
    before={p:digest(Path(p).read_bytes()) for p in originals}
    out.mkdir(parents=True,exist_ok=True)
    (out/'execution-started.json').write_text(dump({'started_at':now(),'authorization':receipt,'request_id':req['id'],'bundle_id':bundle['id']}),encoding='utf-8')
    decide(store,req['id'],approve=True,note='Explicit human approval of the newly described OpenAI transfer and two-call scope: '+receipt['direct_user_response'])
    try:
        provider=OpenAIProvider(settings.model,api_key=settings.api_key)
        record=extract_insights(store,bundle['id'],request_id=req['id'],provider=provider)
        (out/'extracted-insights.json').write_text(dump(record),encoding='utf-8')
        print(dump({'stage':'extraction','status':record['status'],'output':record.get('output')}),flush=True)
        if record['status']=='draft_insights':
            record=review_insights(store,record['id'],request_id=req['id'],provider=provider)
            (out/'reviewed-insights.json').write_text(dump(record),encoding='utf-8')
            print(dump({'stage':'review','status':record['status'],'output':record.get('review_output')}),flush=True)
        if record['status'] in {'reviewed_insights','no_transfer','insufficient_evidence'}:
            pack=prepare_round_context(store,project_id=bundle['project_id'],round_id='after-focused-validation',question='validation baseline insight conditions no_transfer insufficient_evidence',constraints=['Reference only; no experiment or integration permission'])
            (out/'next-round-context.json').write_text(dump(pack),encoding='utf-8')
            (out/'next-round-context.ko.md').write_text(round_context_markdown(pack),encoding='utf-8')
            (out/'retrieval-check.json').write_text(dump({'source_present':any(c['source_id']==record['id'] for c in pack['hits']+pack['project_cautions']),'freshness':validate_round_context(store,pack['id'])}),encoding='utf-8')
    finally:
        usage=usage_report(store,request_id=req['id'])
        (out/'usage.json').write_text(dump(usage),encoding='utf-8');(out/'usage.ko.md').write_text(report_markdown(usage),encoding='utf-8')
        after={p:digest(Path(p).read_bytes()) for p in before}
        (out/'isolation.json').write_text(dump({'checked_at':now(),'original_files_checked':len(before),'unchanged':before==after,'before_sha256':before,'after_sha256':after,'new_training_runs':0,'new_external_searches':0,'submissions':0}),encoding='utf-8')
        export_wiki(store,root/'vault-insight-preview-20261029')
        print(dump({'provider_calls':usage['provider_calls'],'tokens':usage['tokens'],'cost':usage['cost'],'original_files_unchanged':before==after}),flush=True)

if __name__=='__main__':main()