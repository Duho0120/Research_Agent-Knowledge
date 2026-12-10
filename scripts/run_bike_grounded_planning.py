"""Two explicitly approved high-cost calls: next-plan generation and review only."""
from pathlib import Path
import argparse,json
from research_knowledge.store import Store,dump,digest,now
from research_knowledge.approval import decide
from research_knowledge.autoplanning import generate_plan,review_generated_plan
from research_knowledge.local_app import load_local_app_settings
from research_knowledge.analysis import OpenAIProvider
from research_knowledge.planning import state_digest
from research_knowledge.telemetry import usage_report,report_markdown
from research_knowledge.wiki import export_wiki


def main():
    root=Path(__file__).resolve().parents[1];out=root/'output/bike-autoplanning-20261027'
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--approval-receipt',type=Path);args=parser.parse_args()
    if args.approval_receipt is None:
        print(dump({'mode':'preview_no_network','max_calls':2,'model':'gpt-5.5','images':0,
            'steps':['Generate from retrieved paper/experiment/caution records','Critical review of the generated draft'],
            'training':False,'submission':False,'original_integration':False,'automatic_retry':False}))
        return
    receipt=json.loads(args.approval_receipt.read_text(encoding='utf-8'))
    if not (receipt.get('user_response')=='계획 생성·비판 검토 2회 승인' and receipt.get('max_calls')==2
            and receipt.get('model')=='gpt-5.5' and receipt.get('max_images')==0 and receipt.get('external_paper_transfer') is True):
        raise SystemExit('Explicit scoped user approval required')
    if (out/'generated-plan.json').exists() or (out/'execution-started.json').exists():raise SystemExit('Already attempted; inspect result before any retry')
    store=Store(root/'data/bike-completion-20261027')
    preview=json.loads((out/'input-preview.json').read_text(encoding='utf-8'))
    state=json.loads((out/'state.json').read_text(encoding='utf-8'))
    if state_digest(state)!=preview['state_sha256']:raise SystemExit('Prepared state changed')
    req=store.get('request',preview['pending_request_id'])
    if req['status']!='pending' or req['usage']['calls']!=0:raise SystemExit('Request is not untouched pending scope')
    settings=load_local_app_settings(Path.home()/'ResearchAgent',credential_source='environment')
    if settings.model!='gpt-5.5':raise SystemExit('High-cost policy changed')
    originals=json.loads((root/'output/bike-critique-recheck-20261027/final-isolation.json').read_text(encoding='utf-8'))['current_sha256']
    before={p:digest(Path(p).read_bytes()) for p in originals}
    (out/'execution-started.json').write_text(dump({'started_at':now(),'approval':receipt,'request_id':req['id'],'new_call_limit':2,'execution_permitted':False}),encoding='utf-8')
    decide(store,req['id'],approve=True,note='Direct human scoped approval: '+receipt['user_response'])
    try:
        provider=OpenAIProvider(settings.model,api_key=settings.api_key)
        gp=generate_plan(store,request_id=req['id'],context_id=preview['context_id'],analysis_id=preview['analysis_id'],
            current_state=state,protocol_options=json.loads((out/'protocol-options.json').read_text(encoding='utf-8')),provider=provider)
        (out/'generated-plan.json').write_text(dump(gp),encoding='utf-8')
        print(dump({'stage':'generation','status':gp['status'],'output':gp.get('output')}),flush=True)
        if gp['status']=='draft_requires_review':
            gp=review_generated_plan(store,gp['id'],request_id=req['id'],current_state=state,provider=provider)
            (out/'reviewed-plan.json').write_text(dump(gp),encoding='utf-8')
            task=store.get('task',gp['review_task_id']);(out/'critical-review.json').write_text(dump(task),encoding='utf-8')
            print(dump({'stage':'review','status':gp['status'],'assessment':task.get('output',{}).get('assessment')}),flush=True)
    finally:
        report=usage_report(store,request_id=req['id'])
        (out/'usage.json').write_text(dump(report),encoding='utf-8');(out/'usage.ko.md').write_text(report_markdown(report),encoding='utf-8')
        after={p:digest(Path(p).read_bytes()) for p in before}
        (out/'paid-isolation.json').write_text(dump({'checked_at':now(),'original_files_checked':len(before),'unchanged':before==after,'training_runs':0,'submissions':0}),encoding='utf-8')
        export_wiki(store,root/'vault-bike-completion-20261027')
        print(dump({'calls':report['provider_calls'],'cost':report['cost'],'original_files_unchanged':before==after}),flush=True)


if __name__=='__main__':main()
