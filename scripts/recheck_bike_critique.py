"""Exactly one newly approved critic recheck; gated copied-data audit, never integration."""
from pathlib import Path
import argparse,json
from research_knowledge.store import Store,dump,digest,now
from research_knowledge.approval import create_request
from research_knowledge.analysis import OpenAIProvider
from research_knowledge.critique import critique_analysis
from research_knowledge.local_app import load_local_app_settings
from research_knowledge.experiment import create_audit_protocol,run_audit
from research_knowledge.telemetry import usage_report,report_markdown
from research_knowledge.wiki import export_wiki


def main():
    root=Path(__file__).resolve().parents[1]
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--approval-receipt',type=Path)
    args=parser.parse_args()
    if args.approval_receipt is None:
        print(dump({'mode':'preview_no_network_or_training','new_paid_calls':1,'new_images':0,
            'external_input':'Stored paper text, source-linked analysis, full hypotheses and fixed audit protocol',
            'model':'gpt-5.5','gated_audit':'2 candidates x 5 fixed folds, only after consistent favorable critique',
            'original_integration':False,'submissions':0,'automatic_retry':False}))
        return
    receipt=json.loads(args.approval_receipt.read_text(encoding='utf-8'))
    if not (receipt.get('user_response')=='비판 검토 1회와 통과 시 격리 비교 승인' and receipt.get('max_calls')==1
            and receipt.get('max_images')==0 and receipt.get('model')=='gpt-5.5' and receipt.get('external_paper_transfer') is True):
        raise SystemExit('Exact scoped approval missing')
    out=root/'output/bike-critique-recheck-20261027'
    if out.exists():raise SystemExit('Recheck already prepared; inspect before any retry')
    out.mkdir(parents=True)
    store=Store(root/'data/bike-completion-20261027')
    base=root/'output/bike-completion-20261027'
    analysis=json.loads((base/'effective-analysis.json').read_text(encoding='utf-8'))
    protocol=json.loads((base/'protocol.json').read_text(encoding='utf-8'))
    settings=load_local_app_settings(Path.home()/'ResearchAgent',credential_source='environment')
    if settings.model!='gpt-5.5':raise SystemExit('High-cost policy changed')
    req=create_request(store,origin='user',operation='analyze',question=analysis['context']['question'],
        reason='Explicitly approved one corrected critical review and conditionally a copied-data audit',
        intent=receipt['user_response'],paper_sha=store.get('paper',analysis['paper_id'])['sha256'],
        external=True,model=settings.model,max_calls=1,max_images=0)
    (out/'request.json').write_text(dump(req),encoding='utf-8');(out/'authorization.json').write_text(dump(receipt),encoding='utf-8')
    iso=json.loads((base/'final-isolation.json').read_text(encoding='utf-8'))
    before={p:digest(Path(p).read_bytes()) for p in iso['current_sha256']}
    try:
        task=critique_analysis(store,analysis['id'],request_id=req['id'],provider=OpenAIProvider(settings.model,api_key=settings.api_key),protocol=protocol)
        (out/'critique.json').write_text(dump(task),encoding='utf-8')
        print(dump({'stage':'critique','status':task['status'],'output':task.get('output'),'diagnostic':task.get('failure_diagnostic')}),flush=True)
        output=task.get('output',{})
        if task['status']=='completed' and output.get('standalone_audit_safe') and not output.get('blocking_issues') and output.get('assessment',{}).get('decision')=='candidate':
            ap=create_audit_protocol(store,protocol,analysis_id=analysis['id'],critique_task_id=task['id'])
            inputs=store.root/'audit-inputs';inputs.mkdir(exist_ok=True);target=inputs/'train.csv'
            raw=(root/'data/bike-audit-inputs-20261027/train.csv').read_bytes()
            if digest(raw)!=protocol['dataset_sha256']:raise SystemExit('Prepared source copy changed')
            if target.exists() and digest(target.read_bytes())!=protocol['dataset_sha256']:raise SystemExit('Audit target differs')
            if not target.exists():target.write_bytes(raw)
            result=run_audit(store,ap['id'],train_csv=target)
            (out/'audit-result.json').write_text(dump(result),encoding='utf-8')
            if result['status']=='completed':
                from research_knowledge.round_memory import bind_knowledge,index_project
                bind_knowledge(store,'bike-sharing-demand','audit_result',result['id'])
                index_project(store,'bike-sharing-demand')
            print(dump({'stage':'audit','status':result['status'],'learning':result.get('learning')}),flush=True)
        else:
            (out/'audit-held.json').write_text(dump({'status':'held','reason':'No completed consistent favorable critique','task_id':task['id'],'training_runs':0}),encoding='utf-8')
    finally:
        report=usage_report(store,request_id=req['id'])
        (out/'usage.json').write_text(dump(report),encoding='utf-8');(out/'usage.ko.md').write_text(report_markdown(report),encoding='utf-8')
        after={p:digest(Path(p).read_bytes()) for p in before}
        (out/'isolation.json').write_text(dump({'checked_at':now(),'original_files_checked':len(before),'unchanged':before==after,'submissions':0}),encoding='utf-8')
        export_wiki(store,root/'vault-bike-completion-20261027')
        print(dump({'new_request_usage':store.get('request',req['id'])['usage'],'original_files_unchanged':before==after}),flush=True)


if __name__=='__main__':main()
