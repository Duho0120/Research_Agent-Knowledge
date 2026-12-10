"""Register Codex's inspected sources and demonstrate need-driven local lookup only."""
from pathlib import Path
import json,re
from research_knowledge.store import Store,dump
from research_knowledge.literature import register_literature,lookup_for_need,propose_need_reading
from research_knowledge.wiki import export_wiki
root=Path(__file__).resolve().parents[1];out=root/'output/multi-paper-20261030'
if (out/'need-driven-demo.json').exists():raise SystemExit('Demo already exists; avoid duplicate history')
store=Store(root/'data/multi-paper-20261030/store');corpus=json.loads((out/'prepared-corpus.json').read_text(encoding='utf-8'))
notes={
'recomp':{'topics':['faithfulness','comprehensiveness','출처충실성','정보충분성'],'uses':['압축/선택 후에도 과제에 필요한 조건이 남는지 점검할 때 참고'],
         'summary':'과제별 근거 선택과 요약의 충실성·포괄성을 따로 평가한다는 내용을 확인했다. 현재 시스템에서 무손실/효율 향상을 입증한 근거는 아니다.',
         'questions':['현재 실험에 필요한 조건이 누락됐는가?','학습 압축기와 직접 선택 읽기의 차이는 무엇인가?'],'anchor':'Faithfulness:'},
'adaptive-rag':{'topics':['routing','complexity','질문난도','읽기단계'],'uses':['질문에 필요한 읽기 깊이를 달리 정하고 라벨 오류 가능성을 점검할 때 참고'],
         'summary':'질문별 처리 전략을 선택하고 분류기의 자동 라벨 오류 가능성을 한계로 남긴다. 논문 수 자체가 읽기 난도나 충분성은 아니다.',
         'questions':['현재 질문은 저장 근거로 답할 수 있는가?','추가 읽기 판정이 틀릴 때 어떻게 알아낼 것인가?'],'anchor':'labeling process'},
'lost-middle':{'topics':['position','distractor','위치편향','긴문맥'],'uses':['동일한 근거의 배치 순서를 바꾸었을 때 조건 누락이 생기는지 평가할 때 참고'],
         'summary':'해당 연구의 역사적 모델·QA 설정에서 관련 문서 위치에 따른 성능 차이를 확인했다. 현재 모델에서도 같은 현상이라고 단정하지 않는다.',
         'questions':['현재 모델의 근거 위치 강건성은 측정됐는가?','무관 근거가 조건·반례 활용을 방해하는가?'],'anchor':'Using more'},
'alce':{'topics':['NLI','citation','인용지지','출처검토'],'uses':['주장에 붙은 인용이 실제로 지지하는지 평가하고 자동 평가의 한계를 확인할 때 참고'],
         'summary':'답의 정확성과 인용의 지원 범위·관련성을 구분한다. 인용 존재만으로 의미 지지를 확정할 수 없으며 NLI 평가에도 한계가 있다.',
         'questions':['현재 출력의 어느 주장이 인용으로 지지되는가?','부분 지원을 자동 평가가 놓치지 않는가?'],'anchor':'quality evaluation'}
}
registered=[]
for packet in corpus['packets']:
    n=notes[packet['title']];eid=packet['reading_roles']['limits'][0];e=store.get('evidence',eid)
    pattern=r'\s+'.join(re.escape(x) for x in n['anchor'].split())
    match=re.search(pattern,e['text'],re.I)
    if not match:raise ValueError('Manual reading anchor not found: '+packet['title'])
    end=e['text'].find('.',match.end());end=end+1 if end!=-1 else min(len(e['text']),match.end()+180)
    quote=e['text'][match.start():end]
    if len(quote)<12:quote=e['text'][match.start():match.start()+150]
    existing=next((x for x in store.all('literature_note') if x['source_id']==packet['paper_id'] and x['project_id']==corpus['project_id'] and x['origin']=='codex_direct_source_inspection_not_paid_synthesis_output' and x['reading_note']==n['summary']),None)
    r=existing or register_literature(store,project_id=corpus['project_id'],source_kind='paper',source_id=packet['paper_id'],reading_level='focused_read',
        known_topics=n['topics'],possible_uses=n['uses'],open_questions=n['questions'],reading_note=n['summary'],
        evidence_refs=[{'evidence_id':eid,'quote':quote}],bundle_id=packet['bundle_id'],origin='codex_direct_source_inspection_not_paid_synthesis_output')
    registered.append({'paper':packet['title'],'note_id':r['id'],'reading_level':r['reading_level']})
results=[]
for question,query,aspects in [
 ('当前输出的引用是否实际支持论断？','NLI citation',['현재 출력의 주장-인용 지지 판정','자동 평가의 부분 지원 한계']),
 ('Does evidence position affect condition omission in this experiment?','position distractor',['동일 근거의 위치 변화','현재 모델로의 전이 조건'])]:
    if query=='NLI citation':question='이번 출력에 인용은 있지만 실제 주장을 지지하지 않는 문제를 어떻게 점검할까?'
    need=lookup_for_need(store,project_id=corpus['project_id'],round_id='need-driven-example',question=question,reason='Demonstration of a current experiment need, not a fixed paper reading queue',query=query)
    if not need['hits']:raise ValueError('Expected locally registered topic not retrieved')
    intent=propose_need_reading(store,need['id'],need['hits'][0]['note_id'],required_aspects=aspects,reason='Inspect only the source needed for this current question')
    results.append({'need_id':need['id'],'question':question,'query':query,'matched_titles':[x['title'] for x in need['hits']],
                    'selected_note_id':intent['note_id'],'action':intent['action'],'status':intent['status'],'provider_calls':0})
export_wiki(store,root/'vault-multi-paper-20261030')
(out/'need-driven-demo.json').write_text(dump({'registered':registered,'lookups':results,'new_provider_calls':0,'automatic_reading':False,'failed_paid_output_used_as_knowledge':False}),encoding='utf-8')
print(dump({'registered_count':len(registered),'lookups':results,'new_provider_calls':0}))