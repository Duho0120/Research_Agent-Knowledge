"""Offline reading-scope preview using copied Bike source; never calls an API."""
from pathlib import Path
import json,sqlite3,shutil
from research_knowledge.store import Store,dump,digest
from research_knowledge.insights import prepare_insight,request_insight
from research_knowledge.followups import queue_followups
from research_knowledge.wiki import export_wiki

root=Path(__file__).resolve().parents[1];out=root/'output/insight-workflow-20261029';out.mkdir(parents=True,exist_ok=True)
source=root/'data/bike-completion-20261027';target=root/'data/insight-preview-20261029'
if (out/'bike-reading-preview.json').exists():raise SystemExit('Preview exists; inspect instead of creating duplicate pending requests')
with sqlite3.connect((source/'knowledge.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
    records=[(kind,json.loads(payload)) for kind,payload in db.execute('SELECT kind,payload FROM records WHERE kind IN (?,?)',('paper','evidence'))]
paper=next(r for kind,r in records if kind=='paper' and r['id']=='P-517963a38751bc37b329')
evidence=[r for kind,r in records if kind=='evidence' and r['paper_id']==paper['id']]
store=Store(target);store.save_paper(paper,evidence)
for asset in {paper['original']}|{e['asset'] for e in evidence if e.get('asset')}:
    src=(source/asset).resolve();dest=(target/asset).resolve()
    if not src.is_relative_to(source.resolve()) or not dest.is_relative_to(target.resolve()):raise ValueError('Asset outside independent stores')
    if src.is_file():dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dest)
context={'project_id':'bike-sharing-demand','round_id':'focused-reading-preview','experiment_id':'isolated-reading-only',
    'question':'현재 가중치 후보의 로컬·제출 점수 불일치를 해석할 때 이 논문의 validation 조건에서 어떤 아이디어를 얻을 수 있는가?',
    'objective':'논문의 적용 조건을 바탕으로 다음 실험의 판단 근거를 얻기','problem':'과거 로컬 개선이 제출 개선으로 이어지지 않았고 proxy별 후보 순위가 달랐다.',
    'constraints':['새 학습·제출·원본 연결 없음','월별 비교는 이 사례의 과거 관찰일 뿐 공통 절차가 아님','현재 런타임과 사용자 인사이트는 갱신하지 않은 과거 사본'],
    'active_axis':None,'baseline':{'trial':'trial_032','source':'historical snapshot, not current runtime'},
    'user_insights':{'status':'not_in_snapshot'},'previous_attempts':[{'trial':'trial_033','observation':'local improved but submitted RMSLE worsened; no causal conclusion'}, {'audit':'AR-ca98178f325048d7','observation':'candidate ranking varies by proxy fold; no hidden-test improvement established'}]}
bundle=prepare_insight(store,paper_id=paper['id'],context=context,evidence_ids=['FP-ddb89d313a83d8f616e1','FP-d0b7746645738456a651'])
req=request_insight(store,bundle['id'],origin='agent',model='gpt-5.5')
oldpath=root/'output/bike-autoplanning-20261027/generated-plan.json';old=json.loads(oldpath.read_text(encoding='utf-8'))
needs=[dict(n,kind=k) for n,k in zip(old['output']['additional_research'],['state_confirmation','execution_permission','source_review'])]
followups=queue_followups(store,needs,source_kind='historical_routing_example',source_id=old['id'],model='gpt-5.5')
for f in followups:
    f.update(classification_origin='local_routing_example_not_new_llm',source_file=str(oldpath),source_file_sha256=digest(oldpath.read_bytes()));store.put('followup',f)
export_wiki(store,root/'vault-insight-preview-20261029')
preview={'mode':'offline_preparation_only','new_paid_calls':0,'new_training_runs':0,'new_external_searches':0,
         'paper_id':paper['id'],'bundle_id':bundle['id'],'reading_scope':bundle['reading_scope'],'request':req,
         'source_evidence_retained':len(evidence),'selected_passages':len(bundle['evidence_ids']),
         'followup_routing_example':[{'type':f['need']['kind'],'status':f['status'],'external_request_id':f['request_id']} for f in followups],
         'classification_note':'Local workflow example based on previously paid output; not a new LLM classification or a change to the original paid record.'}
(out/'bike-reading-preview.json').write_text(dump(preview),encoding='utf-8');(out/'bike-reading-context.json').write_text(dump(context),encoding='utf-8')
print(dump(preview))