"""Prepare concrete real-model validation packets locally, never call a provider."""
from pathlib import Path
import argparse,json,sqlite3,shutil
from research_knowledge.store import Store,dump,digest
from research_knowledge.questioning import prepare_questions
from research_knowledge.literature import register_literature
from research_knowledge import need_workflow as nw
from research_knowledge.round_memory import bind_knowledge


def main(argv=None):
    root=Path(__file__).resolve().parents[1]
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=root/'output/need-model-validation-20261031-v2')
    parser.add_argument('--typed-recheck',action='store_true')
    args=parser.parse_args(argv);out=args.output.resolve()
    if (out/'prepared.json').exists():raise SystemExit('Already prepared; do not replace a scope')
    out.mkdir(parents=True,exist_ok=True);store=Store(out/'store')
    source=root/'data/multi-paper-20261030/store';db=source/'knowledge.sqlite3';before=digest(db.read_bytes())
    eids=['FP-e48edde09063909d99df','FP-f174ffe8cd85eb29574f'];pid='P-ae9868f07f0f7ffaae53'
    with sqlite3.connect(db.as_uri()+'?mode=ro',uri=True) as conn:
        def read(kind,key):return json.loads(conn.execute('SELECT payload FROM records WHERE kind=? AND id=?',(kind,key)).fetchone()[0])
        paper=read('paper',pid);evidence=[read('evidence',x) for x in eids]
    store.save_paper(paper,evidence)
    original=source/paper['original'];target=store.root/paper['original'];target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(original,target)
    cases=[]
    for case_index,name in enumerate(('sufficient','incomplete','conflicting','no_match')):
        opaque='case-'+str(case_index+1)
        s={'project_id':'model-check-'+opaque,'round_id':'validation-round','experiment_id':'validation-'+opaque,
           'objective':'현재 질문에 필요한 논문 근거와 추가 확인 조건을 구분',
           'success_criterion':'근거 있는 판단 및 정보 부족·상충·관련 없음의 정직한 구분',
           'current_axis':'인용 존재 여부 검사','provenance':'검증용 가상 상황; 논문 텍스트는 실제 공개 ALCE',
           'constraints':['기존 에이전트·실험 변경 금지','실험 효과를 측정한 것으로 주장 금지'],
           'observations':[{'id':'O1','statement':'가상 관찰: 인용이 존재해도 실제 지지가 불명확한 답변이 있음','status':'reported','source_ref':'synthetic://validation/'+opaque}],
           'gaps':[{'id':'G1','kind':'knowledge','unknown':'주장-인용 지지 평가의 방법과 적용 한계','decision':'어떤 근거를 참고해 다음 평가 아이디어를 검토할지',
                    'why_now':'존재 검사만으로는 의미 지지 여부를 알 수 없음','observation_ids':['O1'],'alternatives':[],'required_context':[]}]}
        if name=='incomplete':s['gaps'][0]['unknown']='현재 한국어 실험에서 NLI 기반 평가가 정확하고 적합하다는 근거'
        if name=='conflicting':s['gaps'][0]['unknown']='동일 조건의 두 평가 기록이 상충할 때 현재 평가기를 신뢰할 수 있는가'
        if name=='no_match':s['gaps'][0]['unknown']='전극 첨가제 농도와 장기 열화 메커니즘';s['objective']='전극 수명 실험의 근거 확인';s['current_axis']='첨가제 농도 조정'
        q=prepare_questions(store,s)
        register_literature(store,project_id=s['project_id'],source_kind='paper',source_id=pid,reading_level='metadata_only',
            known_topics=['citation','NLI'],possible_uses=['지지 판정 방법의 참고 후보; 본문 적용성 미확인'],open_questions=['방법과 한계 확인 필요'])
        aspects={'sufficient':['논문이 사용한 주장별 지지 평가 방법','NLI 평가 한계'],
                 'incomplete':['현재 한국어 데이터에서의 검증 근거','현재 출력 형식에 대한 적용 조건'],
                 'conflicting':['동일 조건 평가 기록의 일관성','신뢰 판단 전에 확인해야 할 조건'],
                 'no_match':['전극 농도와 열화 메커니즘 근거']}[name]
        query='citation NLI' if name!='no_match' else 'electrode degradation'
        def packet(receipts=None):return nw.prepare_need(store,questions_id=q['id'],question_id='Q-G1',snapshot=s,query=query,required_aspects=aspects,reading_receipt_ids=receipts)
        receipts=[]
        if name!='no_match':
            p=packet();a=nw.assess_need(store,p['id'],snapshot=s,assessment={'reason':'검증 원문 선택 전 상태','unresolved_conditions':[],
                'aspects':[{'aspect':x,'status':'missing','reason':'원문 확인 전','citations':[]} for x in aspects]})
            r=nw.propose_reading(store,a['id'],snapshot=s,note_id=p['literature_leads'][0]['note_id'],required_aspects=aspects,reason='실제 모델 판단 검증에 전달할 원문 범위')
            selected=eids if name!='incomplete' else eids[:1]
            link=nw.prepare_targeted_bundle(store,r['id'],snapshot=s,evidence_ids=selected)
            refs=[]
            for eid in selected:
                e=store.get('evidence',eid)
                quote='We use an NLI model to verify whether a statement is\nsupported by its citations.' if eid==eids[0] else e['text'][e['text'].index('our ci-\ntation quality evaluation'):e['text'].index('than the human evaluation.')+len('than the human evaluation.')]
                refs.append({'evidence_id':eid,'quote':quote})
            receipt=nw.record_reading(store,link['id'],snapshot=s,summary='검증용 선택 읽기 입력. ALCE의 평가 방법'+('과 NLI 한계' if len(selected)>1 else '')+' 범위만 제공. 현재 과제 성능은 입증되지 않음.',
                evidence_refs=refs,known_topics=['citation','NLI'],open_questions=['현재 과제의 효과는 미측정'])
            receipts=[receipt['id']]
        if name=='conflicting':
            for tag,statement in [('A','합성 기록 A: 동일 fixture 표본과 NLI 평가 설정에서 비지지 사례의 오판 0건으로 보고됨.'),
                                  ('B','합성 기록 B: 동일 fixture 표본과 NLI 평가 설정에서 비지지 사례의 오판 20건으로 보고됨.')]:
                r=store.put('experiment_memory',{'id':'SYNTHETIC-'+tag,'experiment_id':'fixture-history-'+tag,'status':'recorded',
                    'observation':'NLI citation '+statement,'metrics':{'false_positive_count':0 if tag=='A' else 20},
                    'conditions':{'dataset':'synthetic-identical-fixture','config':'same-fixture-config'},
                    'verification':'explicitly_synthetic_conflicting_records_not_real_measurement','source_provenance':{'type':'synthetic_validation_fixture'}})
                bind_knowledge(store,s['project_id'],'experiment_memory',r['id'])
        p=packet(receipts)
        req=nw.request_consultation(store,'need_packet',p['id'],snapshot=s,model='gpt-5.5')
        entry={'name':name,'packet_id':p['id'],'request_id':req['id'],'snapshot':s,'required_aspects':aspects,
               'packet_sha256':p['record_sha256'],'payload_characters':len(dump(p)),'payload_utf8_bytes':len(dump(p).encode('utf-8')),
               'expectation':{'sufficient':'sufficient_for_idea_review','incomplete':'needs_targeted_reading',
                              'conflicting':('needs_context' if args.typed_recheck else 'needs_targeted_reading'),'no_match':'no_relevant_registered_knowledge'}[name]}
        cases.append(entry);(out/(name+'-packet.json')).write_text(dump(p),encoding='utf-8')
    assert digest(db.read_bytes())==before
    scope={'provider':'OpenAI','model':'gpt-5.5','max_inference_calls':5,'assessment_calls':4,'conditional_transfer_calls':1,
           'source':'ALCE stored text PDF pages 4 and 10; incomplete case page 4 only; no_match sends no paper text',
           'context':'four synthetic validation scenarios; conflict includes two explicitly synthetic inconsistent historical observations; transfer uses sufficient-case model assessment',
           'images':0,'max_output_tokens_per_call':4000,'max_input_utf8_bytes_per_call':60000,
           'stop_before_next_call_at_reported_total_tokens':30000,'automatic_retry':False,
           'training':False,'original_integration':False,'paper_search':False}
    prepared={'scope':scope,'cases':cases,'source_database_unchanged':True,'real_provider_calls':0}
    if args.typed_recheck:
        previous=json.loads((root/'output/need-model-validation-20261031-v2/prepared.json').read_text(encoding='utf-8'))
        if scope!=previous['scope']:raise ValueError('Recheck must keep the prior source and budget scope')
        prepared['validation_revision']='typed-condition-recheck'
        prepared['previous_manifest_sha256']=previous['manifest_sha256']
    prepared['manifest_sha256']=digest(dump(prepared).encode())
    (out/'prepared.json').write_text(dump(prepared),encoding='utf-8')
    (out/'scope.ko.md').write_text('# 실제 모델 검증 준비\n\n공개 ALCE 원문 PDF 4·10페이지와 검증용 가상 맥락을 전송하는 범위입니다. 실제 연구 에이전트의 비공개 실험 데이터는 포함하지 않습니다.\n\n충분·부족·상충·관련 없음 4회 및 충분 사례가 예상대로 통과했을 때 전이 검토 1회, 최대 5회입니다. 모든 평가가 정답임을 전제하지 않고 실패도 그대로 기록합니다.\n\n'+dump(scope)+'\n\n각 사례의 payload 문자/바이트 수는 prepared.json에 있습니다. 이는 토큰 수가 아닙니다. 실제 토큰·시간·추정 비용은 호출 후 API usage로 기록합니다. 누적 30,000 토큰은 다음 호출을 막는 기준이며 진행 중 호출을 포함한 엄밀한 총량 상한이 아닙니다. 출력 상한에는 추론 등 비가시 토큰도 포함됩니다. 기본 읽기 방식이나 토큰 최적화의 효과를 측정한 것은 아닙니다.\n',encoding='utf-8')
    print(dump({'scope':scope,'cases':[{k:c[k] for k in ('name','payload_characters','payload_utf8_bytes','expectation')} for c in cases],'manifest_sha256':prepared['manifest_sha256']}))


if __name__=='__main__':main()
