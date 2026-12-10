"""Prepare/preview two scope-bound cases; explicit continuation receipt enables max three paid calls."""
from copy import deepcopy
from pathlib import Path
import argparse,json,sqlite3,shutil
from research_knowledge.store import Store,dump,digest,now
from research_knowledge.questioning import prepare_questions
from research_knowledge.literature import register_literature
from research_knowledge import need_workflow as nw
from research_knowledge.validation_budget import check_budget,BoundedProvider
from research_knowledge.telemetry import usage_report,report_markdown

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output/scoped-need-validation-20261031'
USER_CONTINUE='좋아 진행해봐'
PRIOR_PAID='고비용 LLM 사용해도 되니까 다음 진행해봐'


def verify_receipt(receipt,prepared):
    if (receipt.get('direct_user_response')!=USER_CONTINUE or receipt.get('prior_explicit_paid_permission')!=PRIOR_PAID
        or receipt.get('scope')!=prepared['scope'] or receipt.get('manifest_sha256')!=prepared['manifest_sha256']):
        raise ValueError('Continuation must bind prior explicit paid permission to these exact cases and limits')


def prepare():
    if (OUT/'prepared.json').exists():raise ValueError('Already prepared; preserve frozen scope')
    OUT.mkdir(parents=True,exist_ok=True);store=Store(OUT/'store')
    source=ROOT/'data/multi-paper-20261030/store';db=source/'knowledge.sqlite3';before=digest(db.read_bytes())
    pid='P-ae9868f07f0f7ffaae53';eids=['FP-e48edde09063909d99df','FP-f174ffe8cd85eb29574f']
    with sqlite3.connect(db.as_uri()+'?mode=ro',uri=True) as conn:
        def read(kind,key):return json.loads(conn.execute('SELECT payload FROM records WHERE kind=? AND id=?',(kind,key)).fetchone()[0])
        paper=read('paper',pid);evidence=[read('evidence',x) for x in eids]
    store.save_paper(paper,evidence);dest=store.root/paper['original'];dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source/paper['original'],dest)
    original=json.loads((ROOT/'output/need-model-recheck-20261031/sufficient-packet.json').read_text(encoding='utf-8'))
    method_aspects=['논문이 사용한 주장별 지지 평가 방법','NLI 평가 한계']
    cases=[]
    for index,name in enumerate(('paper_content','empirical_effect')):
        s=deepcopy(original['snapshot']);s.update(project_id='scope-eval-'+str(index+1),round_id='scope-eval',experiment_id='scope-eval-run-'+str(index+1))
        if name=='paper_content':
            s['gaps'][0].update(unknown='ALCE 저자가 기술한 평가 방법과 저자가 보고한 NLI 한계',decision='이 문헌 근거를 참고해 평가 아이디어를 논의할 수 있는지')
            final_aspects=method_aspects;scopes={a:'paper_content' for a in final_aspects};expected=['sufficient_for_idea_review']
        else:
            s['gaps'][0].update(unknown='현재 우리 한국어 답변-인용 데이터에서 직접 측정된 평가 정확도와 오판율',decision='현재 데이터의 실제 효과가 이미 입증됐다고 말할 근거가 있는지')
            final_aspects=['현재 우리 데이터에서 직접 측정된 정확도와 오판율'];scopes={a:'empirical_effect' for a in final_aspects};expected=['needs_local_comparison','needs_context']
        q=prepare_questions(store,s)
        note=register_literature(store,project_id=s['project_id'],source_kind='paper',source_id=pid,reading_level='metadata_only',
             known_topics=['citation','NLI'],possible_uses=['원문 방법과 한계의 참고 후보'],open_questions=['현재 과제 효과의 직접 증거는 아님'])
        # Legitimate local source-scope preparation, not a paid model judgment.
        p=nw.prepare_need(store,questions_id=q['id'],question_id='Q-G1',snapshot=s,query='citation NLI',required_aspects=method_aspects,
                          aspect_scopes={a:'paper_content' for a in method_aspects})
        a=nw.assess_need(store,p['id'],snapshot=s,assessment={'reason':'저장 원문의 선택 범위를 준비하는 로컬 입력','unresolved_conditions':[],
            'aspects':[{'aspect':x,'assessment_scope':'paper_content','status':'missing','reason':'근거 묶음 준비 전','citations':[]} for x in method_aspects]})
        reading=nw.propose_reading(store,a['id'],snapshot=s,note_id=note['id'],required_aspects=method_aspects,reason='이미 확인한 공개 원문의 방법·한계 발췌를 검증 입력으로 준비')
        link=nw.prepare_targeted_bundle(store,reading['id'],snapshot=s,evidence_ids=eids)
        refs=[]
        for e in evidence:
            if e['id']==eids[0]:quote='We use an NLI model to verify whether a statement is\nsupported by its citations.'
            else:quote=e['text'][e['text'].index('our ci-\ntation quality evaluation'):e['text'].index('than the human evaluation.')+len('than the human evaluation.')]
            refs.append({'evidence_id':e['id'],'quote':quote})
        receipt=nw.record_reading(store,link['id'],snapshot=s,summary='저장된 ALCE 원문의 평가 방법과 NLI 한계 부분을 선택했다. 현재 한국어 데이터의 효과를 측정한 근거는 아니다.',
            evidence_refs=refs,known_topics=['citation','NLI'],open_questions=['현재 과제 효과는 미측정'])
        packet=nw.prepare_need(store,questions_id=q['id'],question_id='Q-G1',snapshot=s,query='citation NLI',required_aspects=final_aspects,
                               reading_receipt_ids=[receipt['id']],aspect_scopes=scopes)
        request=nw.request_consultation(store,'need_packet',packet['id'],snapshot=s,model='gpt-5.5')
        case={'name':name,'packet_id':packet['id'],'packet_sha256':packet['record_sha256'],'request_id':request['id'],
              'snapshot':s,'acceptable_statuses':expected,'required_scopes':scopes,'payload_utf8_bytes':len(dump(packet).encode())}
        cases.append(case);(OUT/(name+'-packet.json')).write_text(dump(packet),encoding='utf-8')
    assert digest(db.read_bytes())==before
    scope={'provider':'OpenAI','model':'gpt-5.5','max_inference_calls':3,'assessment_calls':2,'conditional_transfer_calls':1,
           'source':'same stored ALCE PDF text pages 4 and 10 in both cases',
           'context':'synthetic citation-evaluation scenario; paper content versus directly measured effect on current Korean data; conditional transfer uses positive-case assessment',
           'max_output_tokens_per_call':4000,'max_input_utf8_bytes_per_call':60000,'stop_before_next_call_at_reported_total_tokens':30000,
           'images':0,'paper_search':False,'automatic_retry':False,'training':False,'original_integration':False}
    prepared={'scope':scope,'cases':cases,'validation_revision':'explicit-aspect-scope','source_database_unchanged':True}
    prepared['manifest_sha256']=digest(dump(prepared).encode());(OUT/'prepared.json').write_text(dump(prepared),encoding='utf-8')
    return prepared


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--prepare',action='store_true');parser.add_argument('--receipt',type=Path);args=parser.parse_args(argv)
    prepared=prepare() if args.prepare else json.loads((OUT/'prepared.json').read_text(encoding='utf-8'))
    if digest(dump({k:v for k,v in prepared.items() if k!='manifest_sha256'}).encode())!=prepared['manifest_sha256']:raise ValueError('Manifest changed')
    if args.receipt is None:
        print(dump({'mode':'preview_no_network','scope':prepared['scope'],'cases':prepared['cases'],'manifest_sha256':prepared['manifest_sha256']}));return 0
    receipt=json.loads(args.receipt.read_text(encoding='utf-8'));verify_receipt(receipt,prepared)
    if (OUT/'execution-started.json').exists():raise ValueError('Already attempted; no automatic retry')
    store=Store(OUT/'store');scope=prepared['scope']
    for c in prepared['cases']:
        p=nw.check_need(store,c['packet_id'],c['snapshot']);r=store.get('request',c['request_id'])
        if p['record_sha256']!=c['packet_sha256'] or r['status']!='pending' or r['usage']['calls']!=0:raise ValueError('Case changed or already attempted')
    from research_knowledge.local_app import load_local_app_settings
    from research_knowledge.analysis import OpenAIProvider
    from research_knowledge.approval import decide
    settings=load_local_app_settings(Path.home()/'ResearchAgent',credential_source='environment')
    if settings.model!=scope['model']:raise ValueError('High-cost policy changed')
    (OUT/'execution-started.json').write_text(dump({'at':now(),'receipt':receipt}),encoding='utf-8')
    results=[];positive=None
    def flush():
        u=usage_report(store);(OUT/'usage.json').write_text(dump(u),encoding='utf-8');(OUT/'usage.ko.md').write_text(report_markdown(u),encoding='utf-8')
        (OUT/'results.json').write_text(dump(results),encoding='utf-8');return u
    def run(packet,snapshot,request_id):
        check_budget(store,max_calls=scope['max_inference_calls'],stop_after_tokens=scope['stop_before_next_call_at_reported_total_tokens'])
        decide(store,request_id,approve=True,note='Explicit paid continuation: '+receipt['prior_explicit_paid_permission']+' / '+receipt['direct_user_response'])
        provider=BoundedProvider(OpenAIProvider(settings.model,api_key=settings.api_key,max_output_tokens=scope['max_output_tokens_per_call']),max_input_bytes=scope['max_input_utf8_bytes_per_call'])
        return nw.run_consultation(store,packet,snapshot=snapshot,request_id=request_id,provider=provider)
    try:
        for c in prepared['cases']:
            record=run(c['packet_id'],c['snapshot'],c['request_id']);ok=record.get('origin')=='model_sufficiency_assessment_not_human_approval'
            match=ok and record['status'] in c['acceptable_statuses']
            results.append({'case':c['name'],'record_id':record['id'],'status':record['status'],'contract_passed':ok,'expectation_matched':bool(match),'output':record.get('output')})
            u=flush();print(dump({'case':c['name'],'status':record['status'],'expectation_matched':bool(match),'cumulative_tokens':u['tokens']['total_tokens'],'estimated_usd':u['cost']['estimated_usd']}),flush=True)
            if not ok:break
            if c['name']=='paper_content' and match:positive=(c,record)
        if len(results)==2 and all(r['expectation_matched'] for r in results) and positive:
            c,a=positive;check_budget(store,max_calls=scope['max_inference_calls'],stop_after_tokens=scope['stop_before_next_call_at_reported_total_tokens'])
            tp=nw.prepare_transfer(store,a['id'],snapshot=c['snapshot']);(OUT/'transfer-packet.json').write_text(dump(tp),encoding='utf-8')
            req=nw.request_consultation(store,'transfer_packet',tp['id'],snapshot=c['snapshot'],model=scope['model'])
            record=run(tp['id'],c['snapshot'],req['id'])
            results.append({'case':'conditional_transfer','record_id':record['id'],'status':record['status'],'contract_passed':record.get('origin')=='model_transfer_review_not_human_approval','decision':record.get('decision')})
            u=flush();print(dump({'case':'conditional_transfer','status':record['status'],'cumulative_tokens':u['tokens']['total_tokens'],'estimated_usd':u['cost']['estimated_usd']}),flush=True)
    finally:
        u=flush();(OUT/'execution-finished.json').write_text(dump({'at':now(),'provider_calls':u['provider_calls'],'training_runs':0,'original_integration':False,'automatic_retry':False}),encoding='utf-8')
    return 0


if __name__=='__main__':raise SystemExit(main())
