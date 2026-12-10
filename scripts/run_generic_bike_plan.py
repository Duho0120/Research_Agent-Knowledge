"""Bike is input data to generic insight extraction/review; never run an experiment."""
from pathlib import Path
import argparse,json,sqlite3,shutil
from research_knowledge.store import Store,dump,digest,now
from research_knowledge.contracts import full_text_evidence
from research_knowledge.insights import prepare_insight,request_insight,extract_insights,review_insights
from research_knowledge.validation_budget import check_budget,BoundedProvider
from research_knowledge.telemetry import usage_report,report_markdown

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'output/domain-audit-bike-20261031/bike-plan'
PAID='고비용 LLM 사용해도 되니까 다음 진행해봐'


def prepare():
    if (OUT/'prepared.json').exists():raise ValueError('Prepared scope exists; preserve it')
    OUT.mkdir(parents=True,exist_ok=True);store=Store(OUT/'store')
    old=ROOT/'data/insight-preview-20261029';db_path=old/'knowledge.sqlite3';before=digest(db_path.read_bytes())
    pid='P-517963a38751bc37b329'
    with sqlite3.connect(db_path.as_uri()+'?mode=ro',uri=True) as db:
        paper=json.loads(db.execute("SELECT payload FROM records WHERE kind='paper' AND id=?",(pid,)).fetchone()[0])
        evidence=[json.loads(row[0]) for row in db.execute("SELECT payload FROM records WHERE kind='evidence'")]
    evidence=[e for e in evidence if e['paper_id']==pid];store.save_paper(paper,evidence)
    dest=store.root/paper['original'];dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(old/paper['original'],dest)
    pages=[e for e in full_text_evidence(store,pid) if e['page'] in [4,5,16]]
    audit=json.loads((ROOT/'output/bike-critique-recheck-20261027/audit-result.json').read_text(encoding='utf-8'))
    state=json.loads((ROOT/'output/bike-autoplanning-20261027/state.json').read_text(encoding='utf-8'))
    observation={'audit_id':audit['id'],'source':'completed isolated historical audit; not a new experiment',
        'fold_results':audit['fold_results'],'feature_columns':audit.get('feature_columns',[]),
        'limits':['One seed and overlapping training histories','Proxy validation days16-19 are not actual days20-end','No unweighted baseline; cannot infer causal benefit of weighting'],
        'source_sha256':audit['source_sha256']}
    context={'project_id':'bike-isolated-literature-next-plan','round_id':'paper-plan-20261031','experiment_id':'historical-bike-plan-only',
        'question':'저장된 후보 순위 변동과 현재 특징 구조를 고려할 때, 이 논문의 적용 조건으로부터 다음 비교 실험을 어떻게 설계하거나 보류할지 한 가지 핵심 아이디어를 제안하라.',
        'objective':'기존 개선축과 기준 모델을 보존하면서 다음 실험의 판단 근거와 비교 설계를 구체화',
        'problem':'과거 가중치 후보의 검증 구간별 우열이 달랐고, 로컬 개선이 제출 개선으로 이어지지 않았다. 원인은 확정되지 않았다.',
        'active_axis':state['active_axis'],'historical_axis':'training_procedure:temporal_sample_weighting',
        'baseline':{'best_trial':state['best_trial'],'base_trial':state['base_trial'],'code_sha256':state['base_code_sha256'],'snapshot_use':'historical copy; current runtime not refreshed'},
        'user_insights':{'status':'unknown_not_refreshed'},
        'previous_attempts':[{'trial':'trial_033','observation':'Historical local improvement did not improve submitted score; not a causal explanation'},observation],
        'experiment_spec':{'task':'Bike Sharing Demand tabular count prediction','metric':'RMSLE','features':audit.get('feature_columns',[]),
           'completed_comparison_id':audit['protocol_id'],'historical_validation_scope':observation['limits'],
           'available_target_information':'Forecast-time availability must be checked; no new lagged feature is authorized or assumed available'},
        'constraints':['계획 작성·비판 검토만 허용. 원래 에이전트·활성 상태·코드·제출·학습 변경 없음.',
           '현재 활성 축과 사용자 인사이트는 미확인이다. 과거 축과 현재 축을 같은 것으로 가정하지 않는다.',
           '다음 계획의 핵심 아이디어는 최대 한 가지. no_transfer와 insufficient_evidence도 유효하다.',
           '완료된 동일 비교를 반복하지 않는다. 새로운 월별 비교나 특정 분할 방식을 자동 요구하지 않는다.',
           '논문의 자기회귀 모델·시차 구조·예측 시점 조건과 현재 특징 구조의 차이를 검토한다.',
           '실험별 지표·분할·데이터 조건은 이 입력에만 속한다. 다른 프로젝트에 일반 규칙으로 전파하지 않는다.']}
    b=prepare_insight(store,paper_id=pid,context=context,evidence_ids=[e['id'] for e in pages])
    req=request_insight(store,b['id'],origin='agent',model='gpt-5.5')
    assert digest(db_path.read_bytes())==before
    scope={'model':'gpt-5.5','max_inference_calls':2,'max_output_tokens_per_call':4000,'max_input_utf8_bytes_per_call':60000,
        'stop_before_next_call_at_reported_total_tokens':30000,'images':0,'automatic_retry':False,
        'external_data':'Public 2015 working paper PDF pages4,5,16 plus saved historical Bike metrics/features/baseline and unrefreshed-state flags; review uses same source and generated draft',
        'original_integration':False,'training':False,'submission':False,'search':False}
    p={'scope':scope,'bundle_id':b['id'],'bundle_sha256':b['bundle_sha256'],'request_id':req['id'],'context':context,
        'source_database_unchanged':True,'selected_pages':[e['page'] for e in pages]}
    p['manifest_sha256']=digest(dump(p).encode());(OUT/'prepared.json').write_text(dump(p),encoding='utf-8')
    return p


def verify_receipt(receipt,p):
    if (receipt.get('prior_paid_authorization')!=PAID or receipt.get('manifest_sha256')!=p['manifest_sha256']
        or receipt.get('scope')!=p['scope'] or not receipt.get('current_bike_continuation_instruction')):
        raise ValueError('Explicit paid continuation, exact Bike scope and manifest required')


def main(argv=None):
    global OUT
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--prepare',action='store_true');parser.add_argument('--receipt',type=Path);parser.add_argument('--output',type=Path,default=OUT);args=parser.parse_args(argv);OUT=args.output.resolve()
    p=prepare() if args.prepare else json.loads((OUT/'prepared.json').read_text(encoding='utf-8'))
    if digest(dump({k:v for k,v in p.items() if k!='manifest_sha256'}).encode())!=p['manifest_sha256']:raise ValueError('Manifest changed')
    if args.receipt is None:
        print(dump({'mode':'preview_no_network','scope':p['scope'],'pages':p['selected_pages'],'context_characters':len(dump(p['context'])),'manifest_sha256':p['manifest_sha256']}));return 0
    receipt=json.loads(args.receipt.read_text(encoding='utf-8'));verify_receipt(receipt,p)
    if (OUT/'execution-started.json').exists():raise ValueError('Already attempted; no retry')
    store=Store(OUT/'store');scope=p['scope']
    from research_knowledge.insights import check_bundle
    if check_bundle(store,p['bundle_id'])['bundle_sha256']!=p['bundle_sha256']:raise ValueError('Reading scope changed')
    from research_knowledge.local_app import load_local_app_settings
    from research_knowledge.analysis import OpenAIProvider
    from research_knowledge.approval import decide
    settings=load_local_app_settings(Path.home()/'ResearchAgent',credential_source='environment')
    if settings.model!=scope['model']:raise ValueError('High-cost model changed')
    req=store.get('request',p['request_id'])
    if req['status']!='pending' or req['usage']['calls']!=0:raise ValueError('Request changed or already attempted')
    (OUT/'execution-started.json').write_text(dump({'at':now(),'receipt':receipt}),encoding='utf-8')
    decide(store,req['id'],approve=True,note='Existing explicit paid authorization and current isolated Bike continuation; no execution')
    def provider():return BoundedProvider(OpenAIProvider(settings.model,api_key=settings.api_key,max_output_tokens=scope['max_output_tokens_per_call']),max_input_bytes=scope['max_input_utf8_bytes_per_call'])
    def flush():
        u=usage_report(store);(OUT/'usage.json').write_text(dump(u),encoding='utf-8');(OUT/'usage.ko.md').write_text(report_markdown(u),encoding='utf-8');return u
    try:
        check_budget(store,max_calls=2,stop_after_tokens=30000)
        result=extract_insights(store,p['bundle_id'],request_id=req['id'],provider=provider());(OUT/'extraction.json').write_text(dump(result),encoding='utf-8')
        print(dump({'stage':'extract','status':result['status']}),flush=True);flush()
        if result['status']=='draft_insights':
            check_budget(store,max_calls=2,stop_after_tokens=30000)
            result=review_insights(store,result['id'],request_id=req['id'],provider=provider());(OUT/'reviewed.json').write_text(dump(result),encoding='utf-8')
            print(dump({'stage':'review','status':result['status'],'review':result.get('review_output')}),flush=True)
    finally:
        u=flush();(OUT/'execution-finished.json').write_text(dump({'at':now(),'calls':u['provider_calls'],'experiment_executions':0,'original_integration':False}),encoding='utf-8')
    return 0


if __name__=='__main__':raise SystemExit(main())
