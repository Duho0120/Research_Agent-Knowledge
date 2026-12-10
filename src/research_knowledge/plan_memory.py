"""Offline projections of discussion plans, reviews and reported outcomes."""
from copy import deepcopy
from math import isfinite
from . import experiment_plans as ep
from .insights import current_sources
from .store import dump,uid,now


def checked_plan(store,key):
    plan=ep.record(store,'experiment_plan',key)
    if plan['status']!='draft_for_independent_review':raise ValueError('No accepted plan draft')
    packet,bundle=ep.check_packet(store,plan['packet_id'])
    task=store.get('task',plan['generation_task_id'])
    request=store.get('request',task['request_id'])
    manifest=request['scope'].get('source_manifest',{})
    if task['status']!='completed' or task.get('output')!=plan['output'] or manifest.get('packet_id')!=packet['id'] or manifest.get('packet_sha256')!=packet['record_sha256']:
        raise ValueError('Draft no longer matches its accepted generation')
    ep.validate_plan(plan['output'],packet,{e['id']:e for e in ep.planning_sources(store,packet,bundle)})
    return plan,packet,bundle


def checked_review(store,key):
    review=ep.record(store,'experiment_plan_review',key)
    if review['status']!='completed_discussion_review':raise ValueError('No accepted independent review')
    plan,packet,bundle=checked_plan(store,review['plan_id'])
    task=store.get('task',review['review_task_id'])
    request=store.get('request',task['request_id'])
    manifest=request['scope'].get('source_manifest',{})
    if manifest.get('packet_kind')!='experiment_plan_review_packet':raise ValueError('Review scope mismatch')
    rp,p,b,original=ep.check_review_packet(store,manifest['packet_id'])
    if rp['record_sha256']!=manifest.get('packet_sha256') or original['id']!=plan['id'] or review['packet_id']!=packet['id'] or task['status']!='completed' or task.get('output')!=review['output']:
        raise ValueError('Review no longer matches its accepted draft and sources')
    ep.validate_review(review['output'],packet,{e['id']:e for e in ep.planning_sources(store,packet,bundle)})
    return review,plan,packet,bundle


def plan_view(store,key):
    raw=store.get('experiment_plan',key)
    result={'record':raw,'sources_current':False,'reuse_status':'needs_recheck','reviews':[], 'execution_authority':False,'empirical_effect':'not_measured'}
    try:
        plan,packet,bundle=checked_plan(store,key)
        reviews=[]
        for row in store.all('experiment_plan_review'):
            if row.get('plan_id')!=key:continue
            if row.get('status')!='completed_discussion_review':
                reviews.append({'id':row['id'],'verdict':'review_failed','accepted':False})
                continue
            checked_review(store,row['id'])
            reviews.append({'id':row['id'],'verdict':row['output']['verdict'],'accepted':True,'output':row['output']})
        verdicts={r['verdict'] for r in reviews}
        state='unreviewed' if not verdicts else next(iter(verdicts)) if len(verdicts)==1 else 'conflicting_reviews'
        from .source_policy import eligibility
        source_gate=eligibility(store,bundle['paper_id'])
        value=plan['output'].get('trial_value_assessment')
        current_policy=packet.get('adoption_policy_version',1)>=2
        adopt=bool(current_policy and source_gate['eligible'] and value and value['decision']=='worth_testing' and state=='keep' and plan['output']['experiment_plan']['decision']=='propose')
        result.update(sources_current=True,reuse_status=state if current_policy else 'needs_policy_recheck',historical_review_status=state,
                      paper_source_gate=source_gate,trial_value_assessment=value,adoption_eligible=adopt,reviews=reviews,packet=packet,bundle=bundle)
    except (ValueError,KeyError):pass
    return result


def archive_plan(store,plan_id):
    """Bind only accepted, intact records to their declared project."""
    plan,packet,bundle=checked_plan(store,plan_id)
    from .round_memory import bind_knowledge,index_project
    bind_knowledge(store,plan['project_id'],'experiment_plan',plan_id)
    for row in store.all('experiment_plan_review'):
        if row.get('plan_id')==plan_id and row.get('status')=='completed_discussion_review':
            checked_review(store,row['id'])
            bind_knowledge(store,plan['project_id'],'experiment_plan_review',row['id'])
    return index_project(store,plan['project_id'])


def record_outcome(store,plan_id,*,status,note,metrics,conditions,provenance,explanation=None):
    plan,packet,bundle=checked_plan(store,plan_id)
    ep.require_text({'note':note,'provenance':provenance},('note','provenance'))
    if status not in {'not_run','user_reported_completed','user_reported_failed'}:raise ValueError('Explicit reported outcome status required')
    if not isinstance(metrics,dict) or not isinstance(conditions,dict):raise ValueError('Explicit metrics and conditions mappings required')
    if any(not isinstance(k,str) or not k.strip() or isinstance(v,bool) or not isinstance(v,(int,float)) or not isfinite(v) for k,v in metrics.items()):raise ValueError('Metrics must be finite numeric measurements')
    if status=='not_run' and metrics:raise ValueError('Not-run records cannot contain measured metrics')
    if status=='user_reported_completed' and (not metrics or not conditions):raise ValueError('Reported completion requires metrics and comparison conditions')
    from .experiment_explanation import validate as validate_explanation
    if explanation is None:
        draft=plan['output']['experiment_plan']
        explanation={
            'question':packet['question'],
            'change':draft['proposed_change'],
            'baseline':draft['baseline_option'],
            'candidate':draft['proposed_change'],
            'conditions':dump(conditions),
            'interpretation':note,
            'next_action':'계획에 기록된 성공 기준 '+draft['success_rule']+' 및 기각 기준 '+draft['reject_rule']+' 에 비추어 비교 결과를 검토해야 합니다.',
            'limitations':['결과를 입력한 사람이 보고한 관찰입니다. 비교 대상별 수치가 없는 경우 개선 여부는 확인할 수 없습니다.'],
            'comparisons':[],
            'measurements':[{'label':key,'value_ref':'/metrics/'+key.replace('~','~0').replace('/','~1')} for key in metrics],
        }
    validate_explanation(explanation,{'metrics':metrics})
    r=ep.seal(store,'experiment_plan_outcome',{'id':uid('EPO'),'created_at':now(),'plan_id':plan_id,'plan_sha256':plan['record_sha256'],
      'project_id':plan['project_id'],'round_id':plan['round_id'],'status':status,'note':note,'metrics':deepcopy(metrics),
      'conditions':deepcopy(conditions),'explanation':deepcopy(explanation),'provenance':provenance,'verification':'user_reported_not_independently_verified' if status!='not_run' else 'not_run_no_effect_measurement',
      'execution_authority':False,'original_integration_permitted':False})
    from .round_memory import bind_knowledge,index_project
    from .candidate_lineage import attach_reported_outcome
    attach_reported_outcome(store,r)
    bind_knowledge(store,r['project_id'],'experiment_plan_outcome',r['id']);index_project(store,r['project_id'])
    return r


def checked_outcome(store,key):
    r=ep.record(store,'experiment_plan_outcome',key);plan,packet,bundle=checked_plan(store,r['plan_id'])
    if r['plan_sha256']!=plan['record_sha256']:raise ValueError('Outcome points to a changed plan')
    return r,plan,packet,bundle


def memory_projections(store,kind,key):
    if kind=='experiment_plan_outcome':
        r,plan,packet,bundle=checked_outcome(store,key)
        return [('reported-outcome','caution' if r['status']=='not_run' else 'experimental_observation',
                 dump({'question':packet['question'],'reported_outcome':r,'not_automatically_verified':True}),[],
                 {'verification':r['verification'],'empirical_effect':'not_measured' if r['status']=='not_run' else 'user_reported_only'})]
    if kind=='experiment_plan_review':
        r,plan,packet,bundle=checked_review(store,key)
        # Include the decision context even when only the review is bound.
        return [('independent-review','caution',dump({'question':packet['question'],'paper_assessment':plan['output']['paper_assessment'],
             'proposed_change':plan['output']['experiment_plan']['proposed_change'],'model_review':r['output'],'empirical_effect':'not_measured'}),
             list(dict.fromkeys(c['evidence_id'] for c in r['output']['citations'])),
             {'verification':'independent_model_review_not_human_approval','plan_id':plan['id'],'verdict':r['output']['verdict']})]
    v=plan_view(store,key)
    if not v['sources_current']:return []
    plan=v['record'];p=v['packet'];b=v['bundle'];o=plan['output']
    citations=o['paper_assessment']['citations']+o['experiment_plan']['paper_citations']
    eids=list(dict.fromkeys(c['evidence_id'] for c in citations))
    decision={'question':p['question'],'historical_experiment_context':b['context'],'paper_assessment':o['paper_assessment'],'experiment_plan':o['experiment_plan'],
       'recorded_observations':p['observations'],'reading_gate':p.get('reading_gate',{'status':'needs_reading'}),
       'paper_source_gate':v.get('paper_source_gate'),'trial_value_assessment':v.get('trial_value_assessment'),'adoption_eligible':v.get('adoption_eligible',False),
       'reading_scope':b['reading_scope'],'unreviewed_scope':o['unreviewed_scope'],
       'independent_reviews':v['reviews'],'reuse_status':v['reuse_status'],'empirical_effect':'not_measured','execution_authority':False}
    role='plan_decision' if v['reuse_status']=='keep' and o['experiment_plan']['decision']=='propose' else 'caution'
    return [('discussion-plan',role,dump(decision),eids,{'verification':'discussion_candidate_not_tested','reuse_status':v['reuse_status'],'motivation':o['experiment_plan']['motivation']}),
      ('limits','caution',dump({'plan_id':key,'reuse_status':v['reuse_status'],'paper_decision':o['paper_assessment']['decision'],
       'missing_prerequisites':o['experiment_plan']['missing_prerequisites'],'unmeasured_effects':o['experiment_plan']['unmeasured_effects'],
       'unreviewed_scope':o['unreviewed_scope'],'rule':'Discussion only; no execution authority or measured improvement.'}),[],{'verification':'discussion_limits'})]


def plan_markdown(store,key):
    v=plan_view(store,key);r=v['record'];o=r.get('output') or {}
    lines=[f"# 실험 계획 · {key}",'',f"- 출처 최신 상태: {v['sources_current']}",f"- 재사용 상태: {v['reuse_status']}",
      '- 검토 후보이며 실행 권한 없음. 실제 개선 효과는 측정하지 않았습니다.','']
    if not v['sources_current']:return '\n'.join(lines+['원문·계획·검토 상태가 변경됐거나 생성에 실패했습니다. 이전 출력은 원본 기록에 보관하며 활성 지식으로 내보내지 않습니다.'])+'\n'
    a=o['paper_assessment'];e=o['experiment_plan'];p=v['packet'];b=v['bundle']
    lines += [f"- 프로젝트: {r['project_id']} / 회차: {r['round_id']}",f"- 논문: [[papers/{b['paper_id']}]]",'', '## 현재 질문','',p['question'],'', '## 보존한 실험 맥락 (현재 상태 갱신 아님)','',dump(b['context']),'',
      '## 논문 이해 관문','',dump(p.get('reading_gate',{'status':'needs_reading'})),'','## 논문 적용 판단','',f"{a['decision']}: {a['why']}",'','## 계획과 출처','',f"- 계획: {e['decision']}",f"- 동기: {e['motivation']}",f"- 논문 역할: {e['paper_role']}",'']
    lines += ['## 논문 자료 신원 관문','',dump(v.get('paper_source_gate',{})),'','## 현재 실험에서 시험할 가치','',
              dump(v.get('trial_value_assessment') or {'status':'needs_policy_recheck','reason':'Historical record lacks separate trial-value assessment'}),
              '',f"- 현재 정책의 채택 후보 조건: {v.get('adoption_eligible',False)}",'- 시험 가치는 모델 판단이며 성능 개선이나 실행 승인이 아닙니다.','']
    for name,label in [('objective','목표'),('proposed_change','핵심 변경'),('comparison','비교'),('metric','지표'),('metric_direction','방향'),('success_rule','성공 기준'),('reject_rule','기각 기준'),('baseline_option','기존 방식'),('simpler_option','단순 대안'),('no_change_option','변경 안 함'),('expected_benefit','기대 효과 (미검증)')]:
        lines += [f"- {label}: {e[name]}"]
    for field,label in [('fixed_conditions','고정 조건'),('missing_prerequisites','실행 전 미완료 조건'),('unmeasured_effects','아직 측정하지 않은 효과')]:
        lines += ['',f'## {label}','']+[f'- {x}' for x in e[field]]
    lines += ['','## 원문 인용 (의미적 지지까지 자동 확정한 것은 아님)','']
    for c in a['citations']+e['paper_citations']:
        source=store.get('evidence',c['evidence_id']);lines += [f"- [[evidence/{source['id']}]] · PDF {source['page']}쪽",'', '> '+c['quote'].replace('\n','\n> '),'']
    lines += ['## 관찰 기록과 출처','']
    for ob in p['observations']:
        lines += [f"### {ob['id']}",'',f"- 출처: {ob['provenance']}",f"- 확인 상태: {ob['verification']}",'',dump(ob),'']
    lines += ['## 독립 검토','']+[f"- [[discussion_reviews/{x['id']}]] · {x['verdict']}" for x in v['reviews']]
    lines += ['','## 결과 환류','']+[f"- [[discussion_outcomes/{x['id']}]] · {x['status']}" for x in store.all('experiment_plan_outcome') if x['plan_id']==key]
    lines += ['','## 읽지 않은 범위','',o['unreviewed_scope']]
    return '\n'.join(lines)+'\n'


def review_markdown(store,key):
    raw=store.get('experiment_plan_review',key)
    lines=[f'# 독립 비판 검토 · {key}','',f"- 계획: [[discussion_plans/{raw['plan_id']}]]",'- 모델 검토이며 사람의 승인·실험 실행·효과 검증이 아닙니다.','']
    try:r,plan,p,b=checked_review(store,key)
    except (ValueError,KeyError):return '\n'.join(lines+['출처 최신 상태: False · needs_recheck 또는 review_failed. 원본 기록은 보관합니다.'])+'\n'
    o=r['output'];lines += [f"- 출처 최신 상태: True",f"- 판정: {o['verdict']}",f"- 시험 가치 판단의 타당성: {o.get('trial_value_valid','historical_not_assessed')}",'',o['reason'],'','## 검토 사항','']
    lines += [f"- {x['severity']}: {x['description']}" for x in o['issues']]
    for field,label in [('recommendations','권고'),('missing_prerequisites','미완료 조건')]:lines += ['',f'## {label}','']+[f'- {x}' for x in o[field]]
    lines += ['','## 검토 원문 근거','']+[f"- [[evidence/{x['evidence_id']}]]: {x['quote']}" for x in o['citations']]
    lines += ['','## 관찰 참조','']+[f"- {x['observation_id']}: {x['reason']}" for x in o['observation_uses']]
    return '\n'.join(lines+['','## 미검토 범위','',o['unreviewed_scope']])+'\n'


def outcome_markdown(store,key):
    raw=store.get('experiment_plan_outcome',key)
    try:r,plan,p,b=checked_outcome(store,key);fresh=True
    except (ValueError,KeyError):r=raw;fresh=False
    from .experiment_explanation import describe,markdown as explanation_markdown
    explanation_text=explanation_markdown(describe(store,'experiment_plan_outcome',key)) if fresh else '원래 계획이 바뀌어 설명을 재확인해야 합니다.'
    return '\n'.join([f'# 계획 결과 환류 · {key}','',f"- 계획: [[discussion_plans/{r['plan_id']}]]",f"- 출처 최신 상태: {fresh}",
       f"- 상태: {r['status']}",f"- 검증: {r['verification']}",'- 사용자 보고 또는 미실행 기록입니다. 자동 실행·독립 측정·일반 효과 증명이 아닙니다.','',explanation_text,'','## 원본 기록','',dump(r)])+'\n'
