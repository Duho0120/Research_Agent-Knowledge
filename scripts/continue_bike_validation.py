"""Continue the isolated paper validation. Each stage is explicit; never retries."""
from pathlib import Path
import argparse,json,shutil,sqlite3
from research_knowledge.store import Store,digest,dump,now
from research_knowledge.approval import create_request
from research_knowledge.analysis import analyze,OpenAIProvider
from research_knowledge.local_app import load_local_app_settings
from research_knowledge.critique import critique_analysis
from research_knowledge.experiment import create_audit_protocol,run_audit
from research_knowledge.telemetry import usage_report,report_markdown
from research_knowledge.wiki import export_wiki

ROOT=Path(__file__).resolve().parents[1]
RUN='bike-completion-20261027'
USER_INSTRUCTION='아직 못한 것을 이어서 진행해보자'
IMAGES=['E-517963a38751-00110-fullpage','E-517963a38751-00452-fullpage','E-517963a38751-00631-fullpage']


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage',choices=['analysis','critique','audit'],default='analysis')
    parser.add_argument('--execute',action='store_true')
    parser.add_argument('--approval-receipt',type=Path)
    args=parser.parse_args()
    if not args.execute:
        print(dump({'mode':'preview_no_network_or_training','stage':args.stage,'max_new_paid_calls':2,
                    'model':'existing local app high-cost policy gpt-5.5','analysis':'complete text plus 3 full-page images',
                    'critique':'only after valid analysis; same exact preregistered protocol',
                    'audit':'only after a completed favorable critique; 2 candidates x 5 fixed folds',
                    'original_integration':False,'submission':False,'automatic_retry':False}))
        return
    approval=None
    if args.stage=='analysis':
        if args.approval_receipt is None:
            raise SystemExit('Explicit scoped user approval receipt required before any paid call or run creation')
        approval=json.loads(args.approval_receipt.read_text(encoding='utf-8'))
        if not (approval.get('user_response')=='해당 범위의 유료 검증 승인' and approval.get('max_calls')==2
                and approval.get('max_images')==3 and approval.get('model')=='gpt-5.5'
                and approval.get('external_paper_transfer') is True):
            raise SystemExit('Receipt does not authorize this exact external processing scope')
    out=ROOT/'output'/RUN;dest=ROOT/'data'/RUN
    if args.stage=='analysis':
        if dest.exists() or out.exists():raise SystemExit('Run exists; inspect it. No implicit retry or reset.')
        dest.mkdir();out.mkdir(parents=True)
        source=ROOT/'data/bike-next-20261027'
        with sqlite3.connect((source/'knowledge.sqlite3').as_uri()+'?mode=ro',uri=True) as src:
            with sqlite3.connect(dest/'knowledge.sqlite3') as dst:src.backup(dst)
        for folder in ('originals','extracted'):shutil.copytree(source/folder,dest/folder)
        store=Store(dest)
        settings=load_local_app_settings(Path.home()/'ResearchAgent',credential_source='environment')
        if settings.model!='gpt-5.5':raise SystemExit('High-cost policy changed; inspect before execution')
        context=json.loads((ROOT/'output/bike-next-20261027/context.json').read_text(encoding='utf-8'))
        context['experiment_id']=RUN
        context['objective']='Read complete text and the three attached figures; separate paper facts and application reasoning. Produce zero or one hypothesis, without forcing adoption.'
        context['constraints'] += [
            'Copy quotes as contiguous exact substrings from a single supplied evidence item; preserve source spelling and punctuation. Do not insert ellipses, join distant passages or paraphrase quotes.',
            'Each evidence_id must be the exact supplied id. Hypothesis evidence_ids must refer only to evidence that is also cited by a quote-checked claim. Return hypotheses=[] when no supported controlled hypothesis is justified.',
            'There may be zero visual observations. Any visual observation must cite one of the three attached image evidence IDs, never a text-only FP ID.',
            'Do not infer that ordinary random K-fold is valid for arbitrary nonstationary Bike demand. Keep theoretical assumptions, simulated observations, and experiment transfer distinct.',
            'Separate critical review is still required; this analysis cannot authorize training or original integration.']
        protocol=json.loads((ROOT/'output/bike-next-20261027/protocol.json').read_text(encoding='utf-8'))
        protocol.update(experiment_id=RUN,user_authorization=USER_INSTRUCTION)
        req=create_request(store,origin='user',operation='analyze',question=context['question'],
                           reason='User requested continuation of the explicitly described unfinished paper analysis, critique and isolated audit.',
                           intent=USER_INSTRUCTION,paper_sha=store.get('paper','P-517963a38751bc37b329')['sha256'],
                           external=True,model=settings.model,max_calls=2,max_images=3)
        (out/'request.json').write_text(dump(req),encoding='utf-8')
        (out/'context.json').write_text(dump(context),encoding='utf-8')
        (out/'protocol.json').write_text(dump(protocol),encoding='utf-8')
        (out/'authorization.json').write_text(dump({'created_at':now(),'direct_user_instruction':USER_INSTRUCTION,'explicit_scope_approval':approval,
            'scope_interpretation':'Continue unfinished same-paper high-cost analysis and critique, then gated isolated audit.',
            'new_call_limit':2,'new_image_limit':3,'search_calls':0,'original_integration':False,'submission':False,
            'prior_requests_unchanged':True,'not_human_source_approval':True}),encoding='utf-8')
    else:
        if not (out/'request.json').is_file():raise SystemExit('Analysis stage has not been prepared')
        store=Store(dest);req=json.loads((out/'request.json').read_text(encoding='utf-8'))
        context=json.loads((out/'context.json').read_text(encoding='utf-8'))
        protocol=json.loads((out/'protocol.json').read_text(encoding='utf-8'))
    manifest=json.loads((ROOT/'output/bike-case/source-manifest.json').read_text(encoding='utf-8'))
    paths=[Path(r['source']) for r in manifest]+[
        Path('C:/Users/USER/Desktop/Research_Agent/demo_workspaces/bike-sharing-demand/data/train.csv'),
        Path('C:/Users/USER/Desktop/Research_Agent/demo_workspaces/bike-sharing-demand/src/features.py')]
    before={str(p):digest(p.read_bytes()) for p in paths}
    try:
        if args.stage=='analysis':
            provider=OpenAIProvider(settings.model,api_key=settings.api_key)
            a=analyze(store,'P-517963a38751bc37b329',req['id'],context,provider=provider,use_external=True,
                      coverage_mode='full_text',visual_evidence_ids=IMAGES)
            (out/'analysis.json').write_text(dump(a),encoding='utf-8')
            print(dump({'stage':'analysis','status':a['status'],'id':a['id'],'claims':len(a['claims']),
                        'hypotheses':len(a['hypotheses']),'diagnostic':a.get('failure_diagnostic'),
                        'candidate_output_id':a.get('candidate_output_id'),'raw_output_id':a.get('raw_output_id')}),flush=True)
        elif args.stage=='critique':
            if (out/'critique.json').exists():raise SystemExit('Critique already recorded; no implicit retry')
            a=json.loads((out/('effective-analysis.json' if (out/'effective-analysis.json').exists() else 'analysis.json')).read_text(encoding='utf-8'))
            if a['status']!='analyzed_unverified':raise SystemExit('No valid analysis; inspect quarantined response locally first')
            settings=load_local_app_settings(Path.home()/'ResearchAgent',credential_source='environment')
            provider=OpenAIProvider(settings.model,api_key=settings.api_key)
            t=critique_analysis(store,a['id'],request_id=req['id'],provider=provider,protocol=protocol)
            (out/'critique.json').write_text(dump(t),encoding='utf-8')
            print(dump({'stage':'critique','status':t['status'],'id':t['id'],'output':t.get('output'),
                        'diagnostic':t.get('failure_diagnostic')}),flush=True)
        else:
            a=json.loads((out/('effective-analysis.json' if (out/'effective-analysis.json').exists() else 'analysis.json')).read_text(encoding='utf-8'))
            t=json.loads((out/'critique.json').read_text(encoding='utf-8'))
            if (out/'audit-result.json').exists():raise SystemExit('Audit already recorded; inspect before rerunning')
            approved=create_audit_protocol(store,protocol,analysis_id=a['id'],critique_task_id=t['id'])
            inputs=dest/'audit-inputs';inputs.mkdir(exist_ok=True)
            raw=(ROOT/'data/bike-audit-inputs-20261027/train.csv').read_bytes()
            if digest(raw)!=protocol['dataset_sha256']:raise SystemExit('Prepared data changed')
            target=inputs/'train.csv'
            if target.exists() and digest(target.read_bytes())!=protocol['dataset_sha256']:raise SystemExit('Target differs')
            if not target.exists():target.write_bytes(raw)
            result=run_audit(store,approved['id'],train_csv=target)
            (out/'audit-result.json').write_text(dump(result),encoding='utf-8')
            print(dump({'stage':'audit','status':result['status'],'learning':result.get('learning'),'elapsed':result['elapsed_seconds']}),flush=True)
    finally:
        report=usage_report(store,experiment_id=RUN)
        (out/'usage.json').write_text(dump(report),encoding='utf-8')
        (out/'usage.ko.md').write_text(report_markdown(report),encoding='utf-8')
        after={p:digest(Path(p).read_bytes()) for p in before}
        (out/(args.stage+'-isolation.json')).write_text(dump({'created_at':now(),'original_files_checked':len(before),
            'unchanged':before==after,'before':before,'after':after,'original_state_writes':0,'submissions':0}),encoding='utf-8')
        export_wiki(store,ROOT/('vault-'+RUN))
        print(dump({'request_usage':store.get('request',req['id'])['usage'],'original_files_unchanged':before==after}),flush=True)


if __name__=='__main__':main()
