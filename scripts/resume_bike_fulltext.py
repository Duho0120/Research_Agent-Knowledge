"""Use the one remaining approved call for complete TEXT analysis. No new approval or retry."""
from pathlib import Path
import json,sys
from research_knowledge.store import Store,digest,dump,now
from research_knowledge.analysis import OpenAIProvider,analyze
from research_knowledge.local_app import load_local_app_settings
from research_knowledge.telemetry import usage_report,report_markdown
from research_knowledge.wiki import export_wiki

root=Path(__file__).resolve().parents[1]
out=root/'output/bike-next-20261027'
store=Store(root/'data/bike-next-20261027')
requests=json.loads((out/'requests.json').read_text(encoding='utf-8'))
request=store.get('request',requests['analysis'])
assert request['scope']['max_calls']==2 and request['usage']['calls']==1, 'Remaining call already consumed or scope changed'
assert request['scope']['max_images']==3 and request['usage']['images']==3, 'Image budget must remain untouched'
assert (out/'external-approval.json').is_file()
result_path=out/'analysis-fulltext-recovery.json'
assert not result_path.exists(), 'Recovery already recorded'
context=json.loads((out/'context.json').read_text(encoding='utf-8'))
context['objective']='Read the COMPLETE stored text; separate paper statements from application reasoning; propose zero or one audit. No images attached in this recovery.'
context['constraints'] += ['This call has NO images. Do not claim a fresh visual review; state visual content that text alone cannot validate.',
                           'This is source analysis only. A separate critical review is still pending; do not authorize training or integration.']
manifest=json.loads((root/'output/bike-case/source-manifest.json').read_text(encoding='utf-8'))
before={r['source']:digest(Path(r['source']).read_bytes()) for r in manifest}
(out/'recovery-context.json').write_text(dump(context),encoding='utf-8')
receipt={'started_at':now(),'request_id':request['id'],'purpose':'remaining approved call: complete text source analysis',
         'new_images':0,'automatic_retries':0,'max_new_calls':1,'original_connection':False,'training':False}
(out/'recovery-execution.json').write_text(dump(receipt),encoding='utf-8')
settings=load_local_app_settings(Path.home()/'ResearchAgent',credential_source='environment')
provider=OpenAIProvider(settings.model,api_key=settings.api_key)
try:
    print('Starting remaining approved high-cost call: full text, zero images, streaming; no retries',flush=True)
    a=analyze(store,'P-517963a38751bc37b329',request['id'],context,provider=provider,use_external=True,
              coverage_mode='full_text',visual_evidence_ids=[])
    result_path.write_text(dump(a),encoding='utf-8')
    print(dump({'analysis_id':a['id'],'status':a['status'],'claims':len(a['claims']),'hypotheses':len(a['hypotheses']),
                'paper_review':a.get('paper_review'),'limitations':a.get('limitations'),'usage':a.get('provider_usage')}),flush=True)
finally:
    report=usage_report(store,experiment_id=context['experiment_id'])
    (out/'usage.json').write_text(dump(report),encoding='utf-8')
    (out/'usage.ko.md').write_text(report_markdown(report),encoding='utf-8')
    reqreport=usage_report(store,request_id=request['id'])
    (out/(request['id']+'-usage.json')).write_text(dump(reqreport),encoding='utf-8')
    (out/(request['id']+'-usage.ko.md')).write_text(report_markdown(reqreport),encoding='utf-8')
    after={p:digest(Path(p).read_bytes()) for p in before}
    isolation={'original_files_checked':len(before),'unchanged':before==after,'before':before,'after':after,'checked_at':now()}
    (out/'recovery-isolation.json').write_text(dump(isolation),encoding='utf-8')
    export_wiki(store,root/'vault-bike-next-20261027')
    print(dump({'budget':store.get('request',request['id'])['usage'],'original_files_unchanged':isolation['unchanged']}),flush=True)
