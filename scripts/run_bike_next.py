"""Reviewable independent validation runner. Explicit execution flag required for paid calls."""
from pathlib import Path
import json,shutil,sqlite3,sys
import pymupdf
from research_knowledge.store import Store,digest,dump
from research_knowledge.approval import create_request
from research_knowledge.local_app import load_local_app_settings
from research_knowledge.analysis import analyze,OpenAIProvider
from research_knowledge.discovery import discover,screen_candidates
from research_knowledge.critique import critique_analysis
from research_knowledge.telemetry import usage_report,report_markdown
from research_knowledge.wiki import export_wiki

root=Path(__file__).resolve().parents[1]
if '--execute-approved-external' not in sys.argv:
    print(dump({'mode':'preview_only_no_network','requires':'Explicit user approval for external search and at most 3 gpt-5.5 calls',
                'steps':['Crossref metadata query (5 candidates)','High-cost metadata screening','Complete stored paper text + 3 full-page images','Critical review of claims and preregistered audit'],
                'scope':'Independent repository only; no original agent integration, training in this runner, or submissions',
                'token_optimization':False}))
    raise SystemExit(0)
out=root/'output/bike-next-20261027';out.mkdir(parents=True,exist_ok=True)
dest=root/'data/bike-next-20261027'
if dest.exists():raise SystemExit('Run exists; inspect the result before any further paid call')
source=root/'data/bike-live-20261027';dest.mkdir()
with sqlite3.connect((source/'knowledge.sqlite3').as_uri()+'?mode=ro',uri=True) as src:
    with sqlite3.connect(dest/'knowledge.sqlite3') as dst:src.backup(dst)
for folder in ('originals','extracted'):shutil.copytree(source/folder,dest/folder)
store=Store(dest);settings=load_local_app_settings(Path.home()/'ResearchAgent',credential_source='environment')
provider=OpenAIProvider(settings.model,api_key=settings.api_key)
protocol=json.loads((out/'protocol.json').read_text(encoding='utf-8'))
manifest=json.loads((root/'output/bike-case/source-manifest.json').read_text(encoding='utf-8'))
before={r['source']:digest(Path(r['source']).read_bytes()) for r in manifest}
question='Assess the assumptions, methods, experiments and limitations of time-series cross-validation and its relevance to a standalone paired validation audit of Bike Sharing temporal weighting.'
case=json.loads((root/'output/bike-case/case.json').read_text(encoding='utf-8'))
context={'experiment_id':protocol['experiment_id'],'question':question,
         'objective':'Read complete stored paper text and three figures; separate paper statements from application reasoning; propose zero or one audit.',
         'paper_version':'Monash working paper10/15 (2015), distinct from 2018 journal article',
         'observed_trials':case['trials'],'current_method':'Chronological80/20; fixed BaggingRegressor with HGB base, log1p target, cyclic hour/month; temporal weighting is the candidate difference.',
         'constraints':['No original agent integration, state/code writes or submission.',
                        'Labels only on days1-19. Days16-19 are a proxy, never a recreation of days20-end.',
                        'No Bike/trial-specific advice in paper claims; use separate application_interpretations.',
                        'Source input coverage does not prove proofs or reproduce findings.',
                        'Independent audit authorized; original held axes and insights unchanged.']}
(out/'context.json').write_text(dump(context),encoding='utf-8')
query='cross-validation evaluating autoregressive time series prediction Bergmeir Hyndman Koo'
intent='User explicitly approved Crossref search and at most three high-cost calls for this isolated validation.'
sr=create_request(store,origin='user',operation='search',question=query,reason='Explicitly approved discovery and high-cost screening',intent=intent,
                  external=True,model=settings.model,max_calls=2,max_images=0)
pr=create_request(store,origin='user',operation='analyze',question=question,reason='Explicitly approved complete source analysis and critical review',intent=intent,
                  paper_sha=store.get('paper','P-517963a38751bc37b329')['sha256'],external=True,model=settings.model,max_calls=2,max_images=3)
(out/'requests.json').write_text(dump({'search':sr['id'],'analysis':pr['id']}),encoding='utf-8')
try:
    print('Crossref metadata discovery: 5 candidates, not full-text reading',flush=True)
    d=discover(store,sr['id'],query=query,limit=5)
    (out/'discovery.json').write_text(dump(d),encoding='utf-8')
    if d['status']=='completed' and d['candidates']:
        t=screen_candidates(store,d['id'],request_id=sr['id'],provider=provider,experiment_context=context)
        (out/'screening.json').write_text(dump(t),encoding='utf-8')
        print(dump({'stage':'screening','status':t['status']}),flush=True)
    paper_id='P-517963a38751bc37b329';paper=store.get('paper',paper_id);old=store.get('evidence','E-517963a38751-00631')
    with pymupdf.open(dest/paper['original']) as pdf:
        image=dict(old,id=old['id']+'-fullpage',asset=f'extracted/{paper_id}/page-013.png',bbox=list(pdf[12].rect),
                   method='native_full_page_visual_context',quality='unverified_full_page_context',original_evidence_id=old['id'])
    store.put('evidence',image)
    print('Full extracted-text analysis with all three figures; no input text clipping',flush=True)
    a=analyze(store,paper_id,pr['id'],context,provider=provider,use_external=True,coverage_mode='full_text',
              visual_evidence_ids=['E-517963a38751-00110-fullpage','E-517963a38751-00452-fullpage',image['id']])
    (out/'analysis-v3.json').write_text(dump(a),encoding='utf-8')
    print(dump({'stage':'analysis','status':a['status'],'claims':len(a['claims']),'coverage':a.get('coverage')}),flush=True)
    if a['status']=='analyzed_unverified':
        t=critique_analysis(store,a['id'],request_id=pr['id'],provider=provider,protocol=protocol)
        (out/'critique.json').write_text(dump(t),encoding='utf-8')
        print(dump({'stage':'critique','status':t['status'],'output':t.get('output')}),flush=True)
finally:
    for request_id in (sr['id'],pr['id']):
        report=usage_report(store,request_id=request_id)
        (out/(request_id+'-usage.json')).write_text(dump(report),encoding='utf-8')
        (out/(request_id+'-usage.ko.md')).write_text(report_markdown(report),encoding='utf-8')
    report=usage_report(store,experiment_id=protocol['experiment_id'])
    (out/'usage.json').write_text(dump(report),encoding='utf-8');(out/'usage.ko.md').write_text(report_markdown(report),encoding='utf-8')
    after={p:digest(Path(p).read_bytes()) for p in before}
    (out/'isolation.json').write_text(dump({'original_files_checked':len(before),'unchanged':before==after}),encoding='utf-8')
    export_wiki(store,root/'vault-bike-next-20261027')
