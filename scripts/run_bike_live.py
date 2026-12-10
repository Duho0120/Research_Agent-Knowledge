"""One explicit paid paper-analysis validation, independent of live experiments."""
from pathlib import Path
import json
import shutil
import sqlite3
import time
import pymupdf
from research_knowledge.store import Store, digest, dump
from research_knowledge.local_app import load_local_app_settings
from research_knowledge.approval import create_request
from research_knowledge.analysis import analyze, OpenAIProvider
from research_knowledge.telemetry import usage_report, report_markdown, measured_stage
from research_knowledge.wiki import export_wiki

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'data/bike-research-case'
DEST=ROOT/'data/bike-live-20261027'
OUT=ROOT/'output/bike-live-20261027'
if DEST.exists():
    raise SystemExit('Live validation data already exists; inspect the recorded run before another paid call')
settings=load_local_app_settings(Path.home()/'ResearchAgent')
print(dump(settings.public()),flush=True)
OUT.mkdir(parents=True,exist_ok=True)
DEST.mkdir(parents=True)
with sqlite3.connect(f'{(SOURCE/"knowledge.sqlite3").as_uri()}?mode=ro',uri=True) as src:
    with sqlite3.connect(DEST/'knowledge.sqlite3') as dst:
        src.backup(dst)
for folder in ('originals','extracted'):
    shutil.copytree(SOURCE/folder,DEST/folder)
store=Store(DEST)
paper=store.get('paper','P-517963a38751bc37b329')
case=json.loads((ROOT/'output/bike-case/case.json').read_text(encoding='utf-8'))
manifest=json.loads((ROOT/'output/bike-case/source-manifest.json').read_text(encoding='utf-8'))
before={x['source']:digest(Path(x['source']).read_bytes()) for x in manifest}
# Estimated figure crops can lose the top of a diagram. Preserve them; add full-page context as new evidence.
visual_ids=[]
with pymupdf.open(DEST/paper['original']) as pdf:
    for oldid in ('E-517963a38751-00110','E-517963a38751-00452'):
        old=store.get('evidence',oldid)
        evidence=dict(old,id=oldid+'-fullpage',asset=f"extracted/{paper['id']}/page-{old['page']:03}.png",
                      bbox=list(pdf[old['page']-1].rect),method='native_full_page_visual_context',
                      original_evidence_id=oldid,quality='unverified_full_page_context',
                      context_note='Full original PDF page supplied to prevent loss from estimated crop')
        store.put('evidence',evidence);visual_ids.append(evidence['id'])
store.rebuild_index()
question='How should cross-validation and out-of-sample evaluation for autoregressive time series inform a validation representativeness audit for Bike Sharing Demand?'
context={
 'experiment_id':'bike-sharing-demand:trial_032-vs-trial_033:isolated-paper-validation',
 'question':question,
 'objective':'Explain applicability and limits of the paper; propose zero or one isolated validation audit, not an assured score improvement',
 'paper_version':'Monash working paper 10/15 (2015), 17 PDF pages including cover; do not confuse with the 2018 journal version',
 'observations':case,
 'current_method':'Saved BaggingRegressor with HistGradientBoostingRegressor base; chronological 80/20 holdout; two time-weighting candidates',
 'constraints':['No original code/state changes, training or submission in this analysis run',
                'Use the saved local app high-cost OpenAI policy; no low-cost substitution',
                'Only provided selected passages and full-page images are analyzed; do not claim all source content was model-read',
                'Do not reactivate held axes or reset attempt budgets',
                'Keep paper statements, agent interpretation and measured observations distinct',
                'Pure autoregressive assumptions may not transfer to exogenous weather/calendar features',
                'Local score improves while historical submitted score worsens; this alone does not prove a validation defect',
                'Any proposed changed-validation score is not directly comparable to the old holdout CV']}
(OUT/'context.json').write_text(dump(context),encoding='utf-8')
req=create_request(store,origin='user',operation='analyze',question=question,
                   reason='User authorized implementation and real high-cost API validation on isolated Bike Sharing case',
                   paper_sha=paper['sha256'],intent='Use the API key already saved in my local app for the high-cost paper feature',
                   external=True,model=settings.model,max_calls=1,max_images=2)
(OUT/'request.json').write_text(dump(req),encoding='utf-8')
print('Starting one paid paper-analysis call with two full-page images',flush=True)
start=time.perf_counter()
try:
    with measured_stage(store,'live_validation_run',request_id=req['id'],paper_id=paper['id'],experiment_id=context['experiment_id']) as run_stage:
        result=analyze(store,paper['id'],req['id'],context,provider=OpenAIProvider(settings.model,api_key=settings.api_key),
                       use_external=True,visual_evidence_ids=visual_ids)
        if result['status']=='failed':
            run_stage['status']='failed'
        (OUT/'analysis.json').write_text(dump(result),encoding='utf-8')
finally:
    report=usage_report(store,request_id=req['id'])
    (OUT/'usage.json').write_text(dump(report),encoding='utf-8')
    (OUT/'usage.ko.md').write_text(report_markdown(report),encoding='utf-8')
    after={name:digest(Path(name).read_bytes()) for name in before}
    check={'original_files_checked':len(before),'unchanged_since_run_start':before==after,
           'elapsed_run_seconds':round(time.perf_counter()-start,6),
           'note':'This run has no training or submission step; original experiments are read-only'}
    (OUT/'isolation.json').write_text(dump(check),encoding='utf-8')
export_wiki(store,ROOT/'vault-bike-live-20261027')
print(dump({'status':result['status'],'analysis_id':result['id'],'claims':len(result['claims']),
            'hypotheses':len(result['hypotheses']),'visual_observations':len(result['visual_observations']),
            'provider_calls':report['provider_calls'],'tokens':report['tokens'],'cost':report['cost'],'isolation':check}),flush=True)

raise SystemExit(1 if result['status']=='failed' else 0)
