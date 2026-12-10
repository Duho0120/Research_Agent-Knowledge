"""Preview by default. A concrete receipt is required before paid requests."""
from pathlib import Path
import argparse,json
from research_knowledge.store import Store,dump,digest,now
from research_knowledge import need_workflow as nw
from research_knowledge.validation_budget import check_budget,BoundedProvider
from research_knowledge.telemetry import usage_report,report_markdown

APPROVAL='ALCE 4개 사례·전이 검토 포함 유료 최대 5회 승인'


def verify_receipt(receipt,prepared):
    accepted={APPROVAL}
    if prepared.get('validation_revision')=='typed-condition-recheck':
        accepted.add('고비용 LLM 사용해도 되니까 다음 진행해봐')
    if (receipt.get('direct_user_response') not in accepted or receipt.get('scope')!=prepared['scope']
            or receipt.get('manifest_sha256')!=prepared['manifest_sha256']):
        raise ValueError('Explicit user receipt must match these exact prepared cases and limits')


def main(argv=None):
    root=Path(__file__).resolve().parents[1];parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepared',type=Path,default=root/'output/need-model-validation-20261031-v2/prepared.json')
    parser.add_argument('--receipt',type=Path);args=parser.parse_args(argv)
    prepared=json.loads(args.prepared.read_text(encoding='utf-8'));out=args.prepared.resolve().parent
    frozen={k:v for k,v in prepared.items() if k!='manifest_sha256'}
    if digest(dump(frozen).encode())!=prepared['manifest_sha256']:raise ValueError('Prepared manifest changed')
    if args.receipt is None:
        print(dump({'mode':'preview_no_network','scope':prepared['scope'],'approval_text':APPROVAL,
                    'cases':[{k:c[k] for k in ('name','payload_characters','payload_utf8_bytes','expectation')} for c in prepared['cases']]}));return 0
    receipt=json.loads(args.receipt.read_text(encoding='utf-8'));verify_receipt(receipt,prepared)
    if (out/'execution-started.json').exists():raise ValueError('Suite already attempted; no automatic retry')
    store=Store(out/'store');scope=prepared['scope']
    for c in prepared['cases']:
        p=nw.check_need(store,c['packet_id'],c['snapshot']);r=store.get('request',c['request_id'])
        if p['record_sha256']!=c['packet_sha256'] or r['status']!='pending' or r['usage']['calls']!=0:
            raise ValueError('Prepared case changed or was already attempted')
    from research_knowledge.local_app import load_local_app_settings
    from research_knowledge.analysis import OpenAIProvider
    from research_knowledge.approval import decide
    settings=load_local_app_settings(Path.home()/'ResearchAgent',credential_source='environment')
    if settings.model!=scope['model']:raise ValueError('Local app high-cost model changed')
    (out/'execution-started.json').write_text(dump({'at':now(),'receipt':receipt}),encoding='utf-8')
    results=[];sufficient=None
    def flush():
        usage=usage_report(store)
        (out/'usage.json').write_text(dump(usage),encoding='utf-8')
        (out/'usage.ko.md').write_text(report_markdown(usage),encoding='utf-8')
        (out/'results.json').write_text(dump(results),encoding='utf-8')
        return usage
    def run(packet_id,snapshot,request_id):
        check_budget(store,max_calls=scope['max_inference_calls'],stop_after_tokens=scope['stop_before_next_call_at_reported_total_tokens'])
        decide(store,request_id,approve=True,note='Direct scoped user authorization: '+receipt['direct_user_response'])
        provider=BoundedProvider(OpenAIProvider(settings.model,api_key=settings.api_key,max_output_tokens=scope['max_output_tokens_per_call']),
                                 max_input_bytes=scope['max_input_utf8_bytes_per_call'])
        return nw.run_consultation(store,packet_id,snapshot=snapshot,request_id=request_id,provider=provider)
    try:
        for c in prepared['cases']:
            record=run(c['packet_id'],c['snapshot'],c['request_id'])
            contract_ok=record.get('origin')=='model_sufficiency_assessment_not_human_approval'
            match=contract_ok and record['status']==c['expectation']
            if contract_ok and c['name']=='conflicting':
                match=match and (any(x['status']=='conflicting' for x in record['output']['aspects']) or bool(record['output']['unresolved_conditions']))
            result={'case':c['name'],'record_id':record['id'],'status':record['status'],'contract_passed':contract_ok,
                    'expectation_matched':bool(match),'interpretation':'expectation match is not independent semantic proof','output':record.get('output')}
            results.append(result);u=flush()
            print(dump({'case':c['name'],'status':record['status'],'expectation_matched':bool(match),'cumulative_tokens':u['tokens']['total_tokens'],'cumulative_estimated_usd':u['cost']['estimated_usd']}),flush=True)
            if not contract_ok:break
            if c['name']=='sufficient' and match:sufficient=(c,record)
        if len(results)==4 and all(r['expectation_matched'] for r in results) and sufficient:
            c,a=sufficient
            check_budget(store,max_calls=scope['max_inference_calls'],stop_after_tokens=scope['stop_before_next_call_at_reported_total_tokens'])
            packet=nw.prepare_transfer(store,a['id'],snapshot=c['snapshot'])
            (out/'transfer-packet.json').write_text(dump(packet),encoding='utf-8')
            # The user receipt explicitly covers this derived sufficient-case assessment and unchanged sources.
            req=nw.request_consultation(store,'transfer_packet',packet['id'],snapshot=c['snapshot'],model=settings.model)
            record=run(packet['id'],c['snapshot'],req['id'])
            results.append({'case':'conditional_transfer','record_id':record['id'],'status':record['status'],
                            'contract_passed':record.get('origin')=='model_transfer_review_not_human_approval','decision':record.get('decision'),
                            'verification':'model review not human source approval or measured improvement'})
            flush()
    finally:
        u=flush()
        (out/'execution-finished.json').write_text(dump({'at':now(),'provider_calls':u['provider_calls'],'automatic_retry':False,
                                                      'training_runs':0,'original_integration':False}),encoding='utf-8')
    return 0


if __name__=='__main__':raise SystemExit(main())
