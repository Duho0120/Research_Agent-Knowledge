"""Explicit retry after credential-source diagnosis; retains the failed attempt."""
from pathlib import Path
import json
from research_knowledge.store import Store,digest,dump
from research_knowledge.local_app import load_local_app_settings
from research_knowledge.approval import create_request
from research_knowledge.analysis import analyze,OpenAIProvider
from research_knowledge.telemetry import usage_report,report_markdown,measured_stage
from research_knowledge.wiki import export_wiki
root=Path(__file__).resolve().parents[1]
out=root/'output/bike-live-20261027';store=Store(root/'data/bike-live-20261027')
settings=load_local_app_settings(Path.home()/'ResearchAgent',credential_source='environment')
context=json.loads((out/'context.json').read_text(encoding='utf-8'))
paper=store.get('paper','P-517963a38751bc37b329')
if any(a.get('status')=='analyzed_unverified' and a.get('experiment_id')==context['experiment_id'] for a in store.all('analysis')):
    raise SystemExit('A completed analysis already exists; inspect it before another paid call')
req=create_request(store,origin='user',operation='analyze',question=context['question'],
                   reason='Explicit retry with authenticated environment credential; initial local-app saved credential failed',
                   paper_sha=paper['sha256'],intent='User asked to find and use the key from local or deployment configuration',
                   external=True,model=settings.model,max_calls=1,max_images=2)
store.put('credential_selection',{'id':req['id'],'request_id':req['id'],'model':settings.model,
                                'source':'explicit_environment_OPENAI_API_KEY','saved_app_credential_used':False})
folder=out/'attempts'/req['id'];folder.mkdir(parents=True)
(folder/'request.json').write_text(dump(req),encoding='utf-8')
manifest=json.loads((root/'output/bike-case/source-manifest.json').read_text(encoding='utf-8'))
before={x['source']:digest(Path(x['source']).read_bytes()) for x in manifest}
print(dump({'model':settings.model,'credential_source':'explicit_environment','request_id':req['id'],'operation':'one paid paper analysis with two full-page images'}),flush=True)
try:
    with measured_stage(store,'live_validation_run',request_id=req['id'],paper_id=paper['id'],experiment_id=context['experiment_id']) as stage:
        result=analyze(store,paper['id'],req['id'],context,provider=OpenAIProvider(settings.model,api_key=settings.api_key),use_external=True,
                       visual_evidence_ids=['E-517963a38751-00110-fullpage','E-517963a38751-00452-fullpage'])
        if result['status']=='failed':stage['status']='failed'
        (folder/'analysis.json').write_text(dump(result),encoding='utf-8')
finally:
    scoped=usage_report(store,request_id=req['id']);combined=usage_report(store)
    (folder/'usage.json').write_text(dump(scoped),encoding='utf-8')
    (folder/'usage.ko.md').write_text(report_markdown(scoped),encoding='utf-8')
    (out/'usage-all.json').write_text(dump(combined),encoding='utf-8')
    (out/'usage-all.ko.md').write_text(report_markdown(combined),encoding='utf-8')
    after={p:digest(Path(p).read_bytes()) for p in before}
    isolation={'original_files_checked':len(before),'unchanged_since_retry_start':before==after,'request_id':req['id']}
    (folder/'isolation.json').write_text(dump(isolation),encoding='utf-8')
export_wiki(store,root/'vault-bike-live-20261027')
print(dump({'status':result['status'],'analysis_id':result['id'],'claims':len(result['claims']),'hypotheses':len(result['hypotheses']),
            'visual_observations':len(result['visual_observations']),'tokens':scoped['tokens'],'cost':scoped['cost'],'isolation':isolation,'output':str(folder)}),flush=True)
raise SystemExit(1 if result['status']=='failed' else 0)
