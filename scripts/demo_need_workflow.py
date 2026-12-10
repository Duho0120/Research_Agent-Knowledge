"""Offline real-source / hypothetical-experiment demonstration. No provider calls.

Reads the old corpus SQLite in read-only mode; writes only to a new isolated output.
Judgments are explicitly authored scenario inputs, not claimed as model outputs.
"""
import argparse
import json
import shutil
import sqlite3
from pathlib import Path
from research_knowledge.store import Store,dump,digest
from research_knowledge.questioning import prepare_questions
from research_knowledge.literature import register_literature
from research_knowledge import need_workflow as nw
from research_knowledge.round_memory import prepare_round_context,round_context_markdown
from research_knowledge.wiki import export_wiki


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',default='output/need-workflow-20261031/demo')
    args=parser.parse_args();root=Path(__file__).resolve().parents[1];out=Path(args.output).resolve()
    if (out/'demo.json').exists():raise SystemExit('Demo exists; choose a fresh output directory')
    out.mkdir(parents=True,exist_ok=True);store=Store(out/'store')
    old=root/'data/multi-paper-20261030/store';db_path=old/'knowledge.sqlite3'
    before=digest(db_path.read_bytes())
    catalog=json.loads((root/'output/multi-paper-20261030/papers.json').read_text(encoding='utf-8'))
    by_title={p['title']:p for p in catalog}
    topic={'recomp':['compression','faithfulness'],'adaptive-rag':['routing','complexity'],
           'lost-middle':['position','distractor'],'alce':['citation','NLI']}
    project='demo-citation-need-workflow'
    with sqlite3.connect(db_path.as_uri()+'?mode=ro',uri=True) as db:
        def old_get(kind,rid):
            return json.loads(db.execute('SELECT payload FROM records WHERE kind=? AND id=?',(kind,rid)).fetchone()[0])
        for spec in catalog:
            p=old_get('paper',spec['paper_id'])
            rows=[json.loads(row[0]) for row in db.execute("SELECT payload FROM records WHERE kind='evidence'")]
            evidence=[e for e in rows if e['paper_id']==p['id']]
            store.save_paper(p,evidence)
            files=[p['original']]+[e['asset'] for e in evidence if e.get('asset')]
            for relative in set(files):
                source=(old/relative).resolve();target=(store.root/relative).resolve()
                if not source.is_relative_to(old.resolve()) or not target.is_relative_to(store.root):raise ValueError('Unsafe asset path')
                if source.is_file():target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)
            register_literature(store,project_id=project,source_kind='paper',source_id=p['id'],reading_level='metadata_only',
                known_topics=topic[spec['title']],possible_uses=['현재 질문과 관련될 때 원문에서 확인할 후보'],open_questions=['본문 적용 조건은 아직 확인하지 않음'])
    s={'project_id':project,'experiment_id':'hypothetical-rag-round-1','round_id':'round-1',
       'objective':'생성 답변의 주장-인용 지지 여부를 정확하게 점검하기',
       'success_criterion':'보류한 고정 답변 집합에서 수동 검토와 평가기의 일치 및 오판 유형 확인',
       'current_axis':'검색 문서 수 확대','provenance':'가상 실험 상황; ALCE 저장 원문은 실제 공개 논문',
       'constraints':['기존 연구 에이전트에 연결하지 않음','실험·평가기 실행 없음','외부 API 호출 없음'],
       'observations':[{'id':'O1','statement':'가상 관찰: 인용이 붙어 있어도 해당 주장을 뒷받침하지 않는 답변이 있음',
                        'source_ref':'synthetic://rag/citation-mismatch','status':'reported'}],
       'gaps':[{'id':'G1','kind':'knowledge','unknown':'주장-인용 지지 평가 방법과 자동 평가의 한계',
                'decision':'문서 수 확대 전에 근거 지지 평가를 보완할 필요성','why_now':'인용 존재 검사만으로 문제를 구분할 수 없음',
                'observation_ids':['O1'],'alternatives':['문서 수 확대 유지','평가 방법 점검 우선'],'required_context':[]}]}
    q=prepare_questions(store,s);aspects=['주장별 인용 지지 평가 방법','자동 평가의 한계']
    def packet(snapshot,questions,receipts=None):
        return nw.prepare_need(store,questions_id=questions['id'],question_id='Q-G1',snapshot=snapshot,query='citation NLI',required_aspects=aspects,reading_receipt_ids=receipts)
    p=packet(s,q)
    missing={'reason':'메타데이터만으로 평가 방법과 한계를 판단할 수 없음','unresolved_conditions':[],
             'aspects':[{'aspect':x,'status':'missing','reason':'선택 원문 확인 전','citations':[]} for x in aspects]}
    a=nw.assess_need(store,p['id'],snapshot=s,assessment=missing)
    assert len(p['literature_leads'])==1 and p['literature_leads'][0]['title']=='alce.pdf'
    reading=nw.propose_reading(store,a['id'],snapshot=s,note_id=p['literature_leads'][0]['note_id'],required_aspects=aspects,reason='현재 질문에는 ALCE의 평가 방법과 한계만 필요함')
    spec=by_title['alce'];eids=spec['reading_roles']['method']+spec['reading_roles']['limits']
    link=nw.prepare_targeted_bundle(store,reading['id'],snapshot=s,evidence_ids=eids)
    method=store.get('evidence',eids[0]);limits=store.get('evidence',eids[1])
    # Exact raw spans, including original hyphenation; no rewritten quote matching.
    mquote='We use an NLI model to verify whether a statement is\nsupported by its citations.'
    start=limits['text'].index('our ci-\ntation quality evaluation')
    stop=limits['text'].index('than the human evaluation.',start)+len('than the human evaluation.')
    lquote=limits['text'][start:stop]
    if mquote not in method['text']:raise ValueError('Source quote changed; inspect manually')
    refs=[{'evidence_id':method['id'],'quote':mquote},{'evidence_id':limits['id'],'quote':lquote}]
    receipt=nw.record_reading(store,link['id'],snapshot=s,
        summary='ALCE는 주장과 인용 근거의 지지를 NLI로 평가한다. NLI 정확도와 부분 지지 판단에 한계를 명시한다. 현재 시스템에서의 효과는 측정하지 않았다.',
        evidence_refs=refs,known_topics=['citation','NLI'],open_questions=['우리 출력과 언어에서의 정확도·오판 유형은 미측정'])
    p2=packet(s,q,[receipt['id']])
    supported={'reason':'한정된 평가 아이디어를 검토할 방법·한계 근거가 있음; 실제 평가기 효과의 입증은 아님','unresolved_conditions':[],
               'aspects':[{'aspect':x,'status':'supported','reason':'시연 작성자가 해당 원문에서 확인한 근거; 독립 의미 검증 완료 아님',
                          'citations':[{'source_id':'E:'+r['evidence_id'],'quote':r['quote']}]} for x,r in zip(aspects,refs)]}
    a2=nw.assess_need(store,p2['id'],snapshot=s,assessment=supported)
    tp=nw.prepare_transfer(store,a2['id'],snapshot=s)
    review={'verdict':'propose','axis_action':'audit','target_axis':'근거 지지 평가를 먼저 점검',
            'rationale':'인용 존재만 확인하는 것과 실제 지지를 판별하는 것은 다름. 문서 수를 바꾸기 전에 오판을 구분할 평가가 필요함.',
            'proposed_change':'고정된 답변-인용 표본에서 주장별 지지 평가와 수동 검토의 불일치를 점검',
            'conditions':'현재 언어·출력 형식의 고정 표본과 수동 판정 기준을 먼저 정의; 실행 전 별도 승인',
            'differences':'ALCE의 QA 데이터와 평가 모델은 현재 실험과 다름. NLI 모델을 그대로 채택하지 않음.',
            'comparison':'같은 답변-인용 쌍에 대해 인용 존재 검사와 주장별 지지 판정의 오판을 비교',
            'success_if':'부분 지지·비지지 오판을 구분하는 데 유용한 추가 정보가 확인됨',
            'reject_if':'수동 검토와의 불일치가 커서 실험 판단에 도움되지 않음',
            'return_condition':'평가가 불안정하면 기존 문서 수 확대 축을 유지하고 해당 판단을 보류',
            'repeat_rationale':'','remaining_unknowns':[],
            'alternatives':{'keep_existing':'기존 문서 수 확대 축 유지','simpler_option':'작은 고정 표본의 수동 오류 분석만 수행','no_change':'새 평가기를 도입하지 않고 현재 계획 유지'},
            'citations':[{'source_id':'E:'+r['evidence_id'],'quote':r['quote']} for r in refs]}
    learning=nw.review_transfer(store,tp['id'],snapshot=s,review=review)
    outcome=nw.record_learning_result(store,learning['id'],outcome='not_run',metrics={},conditions={},
        provenance='demo-script:no-experiment-run',note='이번에는 읽기·판단·저장·재검색 흐름만 시연. 실험 결과는 없음.')
    next_s=json.loads(dump(s));next_s.update(round_id='round-2',experiment_id='hypothetical-rag-round-2')
    next_s['gaps'][0]['decision']='이전 근거 지지 점검 제안을 이번 회차에서 검토할지'
    next_q=prepare_questions(store,next_s);p3=packet(next_s,next_q)
    a3=nw.assess_need(store,p3['id'],snapshot=next_s,assessment=supported)
    tp2=nw.prepare_transfer(store,a3['id'],snapshot=next_s)
    # Explicitly exercise the non-adoption path; no pressure to follow a paper.
    rejected=json.loads(dump(review));rejected.update(verdict='hold',axis_action='retain',target_axis=next_s['current_axis'],
        proposed_change='',rationale='가상 후속 판단: 수동 평가 기준 합의가 아직 없어 새 평가기 도입은 보류',remaining_unknowns=['수동 판정 기준의 합의'])
    held=nw.review_transfer(store,tp2['id'],snapshot=next_s,review=rejected)
    rc=prepare_round_context(store,project_id=project,round_id='round-3',question='citation NLI',constraints=s['constraints'])
    assert any(c['source_id']==learning['id'] for c in rc['hits'])
    assert any(c['source_id']==held['id'] for c in rc['hits']+rc['project_cautions'])
    assert digest(db_path.read_bytes())==before
    export_wiki(store,out/'vault')
    (out/'next-round.ko.md').write_text(round_context_markdown(rc),encoding='utf-8')
    result={'source':'Existing public ALCE PDF, raw excerpts unchanged','experiment':'hypothetical RAG scenario',
        'assessment_origin':'explicitly_authored_demo_inputs_not_live_model_outputs',
        'registered_papers':4,'selected_papers':1,'selected_pages':[method['page'],limits['page']],
        'initial_status':a['status'],'after_reading_status':a2['status'],'next_round_status':a3['status'],
        'learning_id':learning['id'],'held_learning_id':held['id'],'reading_receipt_id':receipt['id'],
        'recalled_ids':[c['source_id'] for c in rc['hits']],
        'provider_calls':len(store.all('usage')),'original_corpus_db_unchanged':True,'experiment_executions':0,
        'metrics':'기록 없음 — 실험 미실행','root_snapshot':s}
    (out/'demo.json').write_text(dump(result),encoding='utf-8')
    lines=['# 질문 → 선택 읽기 → 아이디어 판단 → 다음 회차 재사용', '',
           '실제 공개 논문 저장 원문을 사용했습니다. 실험 상황·충분성 판단·아이디어 검토는 시연 작성자가 작성한 입력입니다. 실제 LLM 판단 결과가 아닙니다.', '',
           '1. 논문 4편을 메타데이터로 등록했습니다. citation NLI 질문에서 ALCE 1편만 선택됐습니다.',
           '2. 처음에는 방법·한계 근거가 없어 추가 읽기 필요로 판정했습니다.',
           '3. ALCE PDF 4·10페이지의 텍스트 근거를 선택하고 인용과 부분 읽기 기록을 저장했습니다. 이미지 검증은 하지 않았습니다.',
           '4. 아이디어 검토에 필요한 방법·한계 근거가 있다는 입력 판단을 기록했습니다. 의미적 충분성의 자동 증명은 아닙니다.',
           '5. 기존 축 유지·더 단순한 수동 분석·변경하지 않기를 비교하고, 평가 점검 축을 제안했습니다. 축을 실제로 바꾸지 않았습니다.',
           '6. 다음 회차에는 원문을 새로 읽거나 API를 호출하지 않고 저장된 원문 근거·이전 제안·미실행 상태를 검색했습니다.',
           '7. 후속 회차에서는 수동 판정 기준이 불명확하다는 시연 조건으로 도입을 보류했습니다. 이 보류 이유도 다음 회차에 검색됐습니다.', '',
           '## 확인한 원문 내용', '',
           'ALCE는 주장별 인용 지지와 무관한 인용을 평가하며 NLI를 사용합니다. 한계에서는 NLI 정확도와 부분 지지 판정의 한계를 밝힙니다.',
           '[공개 논문](https://aclanthology.org/2023.emnlp-main.398/)', '',
           '## 제안한 아이디어', '',review['proposed_change'], '',
           'NLI 모델을 바로 도입하거나 논문 수치를 현재 실험 성능으로 해석하지 않았습니다. 고정 표본·수동 기준·오판 유형의 비교를 제안한 것입니다.', '',
           '## 실제 수행 범위', '',
           '- 외부 API·유료 호출: 0회', '- 실험 학습·추론 평가·제출: 0회',
           '- 성능 개선 측정: 기록 없음', '- 기존 논문 저장소 DB의 해시: 변경 없음',
           '- Obsidian 문서: 이 폴더의 vault/README.md', '- 다음 회차 검색 자료: next-round.ko.md', '',
           '이 시연은 구현 흐름·저장·검색을 검증합니다. LLM 판단 품질, 자연어 검색의 일반 성능, 실제 실험 효과를 입증하지 않습니다.', '']
    (out/'report.ko.md').write_text('\n'.join(lines),encoding='utf-8')
    print(dump(result))


if __name__=='__main__':main()
