"""Six-stage isolated validation under one shared $2 budget; explicit payload approval required."""
from pathlib import Path
import sqlite3,shutil,json,argparse
from research_knowledge.store import Store,dump,digest
from research_knowledge import llm_wiki as lw
from research_knowledge.approval import create_request
from research_knowledge.spending import Budget,BudgetedLLM
from research_knowledge.analysis import OpenAIProvider
from research_knowledge.local_app import load_local_app_settings
from research_knowledge.acquisition import fetch
from research_knowledge.extraction import extract_pdf
from research_knowledge.passages import prepare_paper
from research_knowledge.literature import register_literature
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'output/six-stages-20261101'
def main():
 parser=argparse.ArgumentParser();parser.add_argument('--approval',required=True);args=parser.parse_args()
 if args.approval!='해당 비공개 입력 전송·공유 $2 이하 검증 승인':raise ValueError('Exact approved scope required')
 if (OUT/'started.json').exists():raise ValueError('Already started; never rerun automatically')
 OUT.mkdir(parents=True,exist_ok=True);old=ROOT/'output/llm-wiki-20261031/store';before=digest((old/'knowledge.sqlite3').read_bytes());store=Store(OUT/'store')
 with sqlite3.connect((old/'knowledge.sqlite3').as_uri()+'?mode=ro',uri=True) as src,sqlite3.connect(store.db_path) as dst:src.backup(dst)
 for rel in {p['original'] for p in store.all('paper')}|{e['asset'] for e in store.all('evidence') if e.get('asset')}:
  src=(old/rel).resolve();dst=(store.root/rel).resolve()
  if not src.is_relative_to(old) or not dst.is_relative_to(store.root):raise ValueError('Asset outside store')
  if src.exists():dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst)
 settings=load_local_app_settings(Path.home()/'ResearchAgent',credential_source='environment')
 if settings.model!='gpt-5.5':raise ValueError('High-cost model policy changed')
 budget=Budget(store);intent=args.approval
 (OUT/'started.json').write_text(dump({'user_instruction':intent,'maximum_usd':'2.00','krw_accounting_rate':2000,'original_integration':False}),encoding='utf-8')
 def flush():(OUT/'budget.json').write_text(dump(budget.report()),encoding='utf-8')
 def generate(p,name):
  r=lw.request_update(store,p['id'],model=settings.model,origin='user',intent=intent)
  provider=BudgetedLLM(OpenAIProvider(settings.model,api_key=settings.api_key,max_output_tokens=4000),budget)
  try:
   change=lw.generate(store,p['id'],request_id=r['id'],provider=provider)
   (OUT/(name+'-change.json')).write_text(dump(change),encoding='utf-8');print(dump({'stage':name,'status':change['status']}),flush=True)
  finally:flush()
 prior_id=json.loads((ROOT/'output/llm-wiki-20261031/prepared.json').read_text(encoding='utf-8'))['packet_id'];prior=lw.check_packet(store,prior_id)
 p=lw.prepare(store,project_id=prior['project_id'],topic=prior['topic'],question=prior['question'],sources=prior['source_refs'],related_pages=prior['related_page_ids']);generate(p,'bike')
 url='https://aclanthology.org/2023.emnlp-main.398.pdf'
 r=create_request(store,origin='user',operation='search',question=url,reason='Public PDF acquisition and local registration',external=True,model='public-pdf',max_calls=1,max_images=0,intent=intent)
 acquired=fetch(store,url,r['id']);(OUT/'acquisition.json').write_text(dump(acquired),encoding='utf-8');print('Public PDF downloaded',flush=True)
 r=create_request(store,origin='user',operation='analyze',question='Local extraction and registration only',reason='Approved public PDF',paper_sha=acquired['sha256'],intent=intent,external=False)
 paper=extract_pdf(store,store.root/acquired['path'],r['id']);prepare_paper(store,paper['id'])
 register_literature(store,project_id='citation-evaluation',source_kind='paper',source_id=paper['id'],reading_level='metadata_only',known_topics=['citation','evaluation'],possible_uses=['현재 질문의 근거 선택'],open_questions=['선택하지 않은 부분은 미검토'])
 selected=[]
 for page in (4,10):
  candidates=[e for e in store.all('evidence') if e['paper_id']==paper['id'] and e['page']==page and e['kind']=='passage' and not e.get('superseded') and e.get('role')=='body']
  selected+=sorted(candidates,key=lambda e:len(e['text']),reverse=True)[:2]
 if not selected:raise ValueError('No source passages')
 p=lw.prepare(store,project_id='citation-evaluation',topic='인용 근거 지지 평가와 한계',question='가상의 한국어 답변 평가 실험에서 인용 존재 검사만으로 충분한지 검토할 지식을 정리한다. 실제 한국어 정확도는 미측정이며 논문 방법·한계와 과제 적용 해석을 구분하라.',sources=[{'kind':'evidence','id':e['id']} for e in selected]);generate(p,'citation')
 (OUT/'selected-reading.json').write_text(dump({'paper_id':paper['id'],'pages':[e['page'] for e in selected],'evidence_ids':[e['id'] for e in selected],'whole_paper_read_by_llm':False,'hypothetical_experiment_not_measured':True}),encoding='utf-8')
 assert digest((old/'knowledge.sqlite3').read_bytes())==before
 flush();print('Generation finished; proposals await local review before application',flush=True)
if __name__=='__main__':main()
