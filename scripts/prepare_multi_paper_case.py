"""Local ingest and corpus preparation for four user-requested public papers; no LLM call."""
from pathlib import Path
import json
from research_knowledge.store import Store,dump,digest
from research_knowledge.approval import create_request
from research_knowledge.extraction import extract_pdf
from research_knowledge.contracts import full_text_evidence
from research_knowledge.synthesis import prepare_corpus,request_synthesis
from research_knowledge.wiki import export_wiki
import pymupdf
root=Path(__file__).resolve().parents[1];out=root/'output/multi-paper-20261030'
if (out/'prepared-corpus.json').exists():raise SystemExit('Already prepared; inspect existing scope instead of duplicating')
manifest=json.loads((out/'download-manifest.json').read_text(encoding='utf-8'));store=Store(root/'data/multi-paper-20261030/store')
context={'project_id':'research-agent-knowledge','round_id':'multi-paper-readiness-audit','experiment_id':'isolated-paper-feature-quality-check',
 'question':'우리 논문 기능에서 개요 선별과 아이디어용 근거 읽기를 어떻게 구분하고, 여러 논문의 방법·조건·반례를 종합해 실험 아이디어의 유용성과 출처 타당성을 어떻게 점검할 것인가?',
 'objective':'논문 기능의 읽기 충분성·논문 간 근거 종합·검토 품질을 확인하기',
 'problem':'초록과 결론만으로 방법·평가 조건·한계를 놓칠 수 있고, 인용 존재만으로 의미 지지가 확인되지 않음',
 'constraints':['기존 에이전트·실험 데이터 접근/변경/연결 없음','학습·제출·토큰 효율화 구현 없음','검토할 아이디어는 논문 기능 평가에 한정','논문 결과를 현재 모델/실험의 효과로 일반화하지 않음','이미지 미전송; 그림 전용 핵심 내용은 미확인'],
 'baseline':{'status':'design/functionality baseline only; no performance improvement measured'},
 'previous_attempts':[{'observation':'단일 논문 전체 분석 경로와 선택 근거 읽기 경로의 구조적 테스트만 존재; 다중 논문 모델 품질은 미검증'}],
 'user_insights':{'status':'known','items':[{'insight':'논문 전체 완전 분석보다 실험 아이디어가 목적이며 여러 논문을 종합하되 중요한 조건을 생략하면 안 됨'}]}}
pages={'recomp':{'overview':[1],'method':[3,5],'evaluation':[7],'limits':[9]},
       'adaptive-rag':{'overview':[1],'method':[5],'evaluation':[7],'limits':[9]},
       'lost-middle':{'overview':[1],'method':[3],'evaluation':[5],'limits':[10]},
       'alce':{'overview':[1],'method':[4],'evaluation':[7],'limits':[10]}}
specs=[];reading=[]
for source in manifest:
    key=source['key'];req=create_request(store,origin='user',operation='analyze',question=context['question'],reason='User requested more papers and direct source reading for implementation checks',paper_sha=source['sha256'],intent='더 많은 논문을 찾아서 진행해보고 너도 직접 읽어본 다음 ... 일단 구현 시작해봐',external=False,max_calls=1,max_images=0)
    paper=extract_pdf(store,source['path'],req['id']);full=full_text_evidence(store,paper['id']);by_page={e['page']:e['id'] for e in full}
    spec={'paper_id':paper['id'],'title':key,'work_key':source['url'],'source_url':source['url'],'reading_roles':{role:[by_page[n] for n in nums] for role,nums in pages[key].items()}}
    specs.append(spec);reading.append({'paper':key,'page_count':paper['page_count'],'selected_pages':pages[key],
        'native_chars_retained':paper['total_text_chars'],'warnings':paper['warnings'],
        'actual_reading':'Codex inspected listed method/evaluation/limits pages, not proof or code reproduction',
        'main_text_full_model_read':False,'source_id':paper['id']})
    print(dump({'paper':key,'pages':paper['page_count'],'source_id':paper['id'],'selected_pages':pages[key]}),flush=True)
    if key in {'adaptive-rag','alce'}:
        n=2 if key=='adaptive-rag' else 4
        with pymupdf.open(source['path']) as doc:doc[n-1].get_pixmap(matrix=pymupdf.Matrix(1.25,1.25)).save(out/(key+'-figure-review.png'))
corpus=prepare_corpus(store,context=context,papers=specs);req=request_synthesis(store,corpus['id'],origin='agent',model='gpt-5.5')
(out/'context.json').write_text(dump(context),encoding='utf-8');(out/'papers.json').write_text(dump(specs),encoding='utf-8')
(out/'reading-log.json').write_text(dump(reading),encoding='utf-8');(out/'prepared-corpus.json').write_text(dump(corpus),encoding='utf-8');(out/'pending-request.json').write_text(dump(req),encoding='utf-8')
export_wiki(store,root/'vault-multi-paper-20261030')
print(dump({'corpus_id':corpus['id'],'request_id':req['id'],'request_status':req['status'],'max_calls':2,'images':0,'new_paid_calls':0}),flush=True)