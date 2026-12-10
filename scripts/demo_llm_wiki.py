"""Caller-authored seed/update demo; prepares but does not dispatch a real model request."""
from pathlib import Path
from copy import deepcopy
import sqlite3,shutil,json,re
from research_knowledge.store import Store,dump,digest
from research_knowledge import llm_wiki as lw
from research_knowledge.round_memory import prepare_round_context,validate_round_context,search_memory,round_context_markdown
from research_knowledge.wiki import export_wiki
from research_knowledge.telemetry import usage_report

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'output/llm-wiki-20261031'

def base(title,claims):
 return {'title':title,'claim_changes':[],'claims':claims,'retired_claims':[],'conflicts':[],'open_questions':['현재 실험에 적용할 조건과 실제 성능 효과는 추가 확인이 필요함'],
   'related_pages':[],'unreviewed_scope':'선택 근거만 반영한 부분 지식. 전체 논문·증명·다른 주제의 일반 효과를 검증하지 않았음.'}

def claim(key,text,kind,source,quote,conditions):
 return {'id':key,'text':text,'kind':kind,'source_refs':[{'source_id':source['id'],'quote':quote}],'conditions':conditions}

def main():
 if (OUT/'demo.json').exists():raise ValueError('Demo already exists; do not overwrite its history')
 OUT.mkdir(parents=True,exist_ok=True);old=ROOT/'output/standalone-knowledge-20261031/final/store';before=digest((old/'knowledge.sqlite3').read_bytes());store=Store(OUT/'store')
 with sqlite3.connect((old/'knowledge.sqlite3').as_uri()+'?mode=ro',uri=True) as src,sqlite3.connect(store.db_path) as dst:src.backup(dst)
 for relative in {r['original'] for r in store.all('paper')} | {e['asset'] for e in store.all('evidence') if e.get('asset')}:
  src=(old/relative).resolve();dst=(store.root/relative).resolve()
  if not src.is_relative_to(old) or not dst.is_relative_to(store.root):raise ValueError('Asset outside isolated store')
  if src.is_file():dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst)
 usage=usage_report(store);plan=store.all('experiment_plan')[0];project=plan['project_id'];pid=plan['id']
 evidence=next(e for e in store.all('evidence') if e['page']==5 and e['id']=='FP-603801192af2f200bb47')
 refs=[{'kind':'evidence','id':evidence['id']},{'kind':'experiment_plan','id':pid}]
 a=lw.prepare(store,project_id=project,topic='교차검증의 적용 조건',question='논문 CV 조건과 현재 실험의 적용 범위를 구분해 보존',sources=refs)
 c1=claim('C-source-assumption','선택 논문 부분은 목표값의 시차 변수로 구성한 순수 자기회귀 모델을 전제로 전개한다.','paper_statement',a['sources'][0],
   'xt ∈Rp consists of lagged variables of yt','해당 2015 working paper PDF5 선택 부분. 모든 예측·이미지·검색 과제의 필수 규칙이 아님.')
 c2=claim('C-case-applicability','저장된 Bike 계획 검토에서는 논문을 현재 모델의 CV 변경 근거로 직접 적용하지 않았다.','interpretation',a['sources'][1],plan['output']['paper_assessment']['why'],
   '과거 사본의 계획 판단이며 현재 에이전트 상태나 새로운 실험 결과가 아님.')
 content=base(a['topic'],[c1,c2]);r1=lw.apply(store,lw.propose(store,a['id'],content=content)['id'])
 outcome=store.all('experiment_plan_outcome')[0]
 b=lw.prepare(store,project_id=project,topic='대조군과 효과 해석',question='기존 관찰에서 나온 비교 후보와 미실행 상태를 구분',sources=[{'kind':'experiment_plan','id':pid},{'kind':'experiment_plan_outcome','id':outcome['id']}],related_pages=[a['page_id']])
 bc=base(b['topic'],[
  claim('C-control-proposal','무가중치 대조군 추가는 기존 비교의 해석 공백에서 나온 검토 후보이며 이 CV 논문이 제안한 방법이 아니다.','interpretation',b['sources'][0],plan['output']['experiment_plan']['proposed_change'],'해당 과거 Bike 사례의 조건부 후보. 다른 실험에 대조군 종류를 고정하지 않음.'),
  claim('C-no-new-measurement','이번 계획은 실행되지 않았으므로 새로운 성능 개선이나 인과적 효과를 측정했다고 기록할 수 없다.','interpretation',b['sources'][1],outcome['note'],'not_run 기록. 과거 다른 비교의 수치와 구분.')]);bc['related_pages']=[a['page_id']]
 r2=lw.apply(store,lw.propose(store,b['id'],content=bc)['id'])
 a2=lw.prepare(store,project_id=project,topic=a['topic'],question='관련 대조군 주제와 연결하고 원문 전제의 적용 범위를 명확히 표기',sources=refs,related_pages=[b['page_id']])
 update=deepcopy(content);update['claims'][0]['conditions']+=' 현재 실험에서 시차 특징이 가용한지는 별도로 확인해야 함.'
 update['claim_changes']=[{'id':'C-source-assumption','reason':'논문 전제와 현재 실험의 정보 가용성 확인을 명확히 분리'}];update['related_pages']=[b['page_id']]
 r3=lw.apply(store,lw.propose(store,a2['id'],content=update)['id'])
 assert store.get('wiki_revision',r1['id'])==r1
 rc=prepare_round_context(store,project_id=project,round_id='wiki-reuse-demonstration',question='교차검증 대조군',constraints=['No inference or execution','Historical context only'])
 assert any(x['source_kind']=='wiki_head' for x in rc['hits'])
 saved=deepcopy(evidence);store.put('evidence',dict(evidence,text='DEMO ONLY changed source'))
 assert not lw.view(store,a['page_id'])['sources_current'] and not validate_round_context(store,rc['id'])['sources_current']
 store.put('evidence',saved);assert validate_round_context(store,rc['id'])['sources_current']
 export_wiki(store,OUT/'vault')
 broken=[]
 for f in (OUT/'vault').rglob('*.md'):
  for link in re.findall(r'\[\[([^\]]+)\]\]',f.read_text(encoding='utf-8')):
   if not (OUT/'vault'/(link+'.md')).exists():broken.append(link)
 assert not broken
 assert usage_report(store)==usage and digest((old/'knowledge.sqlite3').read_bytes())==before
 pending=lw.prepare(store,project_id=project,topic=a['topic'],question='선택 논문과 기존 계획을 근거로 현재 주제의 주장을 점검·갱신하고 미확인 사항을 보존',sources=refs,related_pages=[b['page_id']])
 req=lw.request_update(store,pending['id'],model='gpt-5.5')
 (OUT/'prepared.json').write_text(dump({'packet_id':pending['id'],'packet_sha256':pending['record_sha256'],'request_id':req['id'],'project_id':project,
  'scope':'One gpt-5.5 wiki proposal using public PDF5 selected text, saved private Bike plan and existing caller-authored topic pages; no image, no automatic apply, retry, experiment or original integration',
  'max_calls':1,'max_output_tokens':4000,'max_input_utf8_bytes':60000}),encoding='utf-8')
 report={'origin':'caller_reported seed/update demonstration, not actual LLM wiki synthesis','pages':[a['page_id'],b['page_id']],'revisions':[r1['id'],r2['id'],r3['id']],
  'original_revision_unchanged':True,'rag_context_id':rc['id'],'source_change_blocks_reuse':True,'broken_links':broken,'source_store_unchanged':True,
  'new_provider_calls':0,'new_tokens':0,'new_api_cost_usd':'0','pending_real_model_request':req['id'],'lint':lw.lint(store,project)}
 (OUT/'demo.json').write_text(dump(report),encoding='utf-8');(OUT/'next-round.ko.md').write_text(round_context_markdown(rc),encoding='utf-8')
 (OUT/'README.ko.md').write_text(f'''# LLM 위키 계층 구현·로컬 시연

[위키 색인](vault/topic_wiki/index.md) · [다음 회차 검색](next-round.ko.md) · [적용 이력](vault/topic_wiki/log.md) · [검사 결과](demo.json)

주제 2개, 연결, 명시적 주장 수정과 버전 3개를 실제 저장 논문·계획·미실행 기록의 사본에서 만들었습니다. 이번 문장 통합은 Codex가 직접 작성해 caller_reported로 저장했습니다. 외부 LLM이 이 위키를 생성했다고 주장하지 않습니다. 외부 LLM 경로는 별도 승인·1회 호출·토큰/비용 추적·출력 검사·별도 적용으로 구현했고 모의 provider로 검증했습니다. 실제 gpt-5.5 변경안 요청은 pending입니다.

1. [교차검증 적용 조건](vault/topic_wiki/{a['page_id']}.md): 원문 주장과 현재 사례 해석을 구분합니다.
2. [대조군과 효과 해석](vault/topic_wiki/{b['page_id']}.md): 계획의 동기와 미실행을 연결합니다.
3. 교차검증 문서의 변경 이력에서 전후 버전과 수정 이유를 확인합니다.
4. 다음 회차 문서에서 주제 지식이 원문 사실과 다른 파생 지식으로 검색되는지 봅니다.

선택한 PDF5와 저장된 계획만 읽었으며 전체 논문·새 그림을 읽지 않았습니다. 진짜 상충이 발견됐다고 꾸미지 않았습니다. 상충 보존·해소, 가짜 인용·허위 측정 거절, 동시 수정과 출처 변경은 별도 로컬 테스트로 확인합니다. lint는 구조/출처/기록된 상충 검사이며 의미적 상충을 발견하는 LLM 검토가 아닙니다.

추가 API 호출·비용 0, 학습·제출·기존 에이전트 연결 0입니다. 토큰 효율화와 자동 원문 확보·범용 의미 검색은 이번 위키 계층과 별도 범위입니다.
''',encoding='utf-8')
 print(dump(report))

if __name__=='__main__':main()
