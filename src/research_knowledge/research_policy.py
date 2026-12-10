"""Event-driven research gate and review-only experiment notifications. No execution."""
from copy import deepcopy
from .store import uid,now,dump
from .insights import require_text,signature
from .experiment_plans import seal as original_seal,record

def seal(store,kind,value):
 value={k:v for k,v in value.items() if k!="record_sha256"}
 return original_seal(store,kind,value)


def check_need(store,assessment):
 required=('project_id','question','experiment_goal','knowledge_revision','experiment_revision')
 require_text(assessment,required)
 if assessment.get('knowledge_status') not in {'unknown','sufficient','insufficient','conflicting'}:raise ValueError('Explicit knowledge status required')
 for key in ('state_confirmed','local_comparison_can_answer'):
  if not isinstance(assessment.get(key),bool):raise ValueError('Explicit state/comparison assessment required')
 fingerprint=signature({**{k:assessment[k] for k in required},'axis_scope_id':assessment.get('axis_scope_id')})
 if not assessment['state_confirmed']:route='needs_state_confirmation'
 elif assessment['knowledge_status']=='unknown':route='check_existing_knowledge_first'
 elif assessment['knowledge_status']=='sufficient':route='reuse_existing_knowledge'
 elif assessment['local_comparison_can_answer']:route='local_comparison_first'
 elif not assessment.get('why_external','').strip():route='external_need_not_justified'
 else:route='request_user_permission'
 prior=[r for r in store.all('research_gate') if r['fingerprint']==fingerprint and r.get('request_id')]
 if route=='request_user_permission' and prior:route='unchanged_need_already_requested'
 return seal(store,'research_gate',{'id':uid('RG'),'created_at':now(),'assessment':deepcopy(assessment),'project_id':assessment['project_id'],
  'fingerprint':fingerprint,'route':route,'request_id':prior[-1]['request_id'] if prior else None,
  'external_search_performed':False,'execution_authority':False,'method':'caller_supplied_structured_assessment_not_free_log_inference'})


def request_permission(store,gate_id,model='gpt-5.5'):
 g=record(store,'research_gate',gate_id)
 if g['route']!='request_user_permission' or g['request_id']:raise ValueError('Research gate does not permit a fresh permission request')
 if any(r.get('request_id') and r['fingerprint']==g['fingerprint'] for r in store.all('research_gate')):raise ValueError('Unchanged research need already requested')
 from .approval import create_request
 a=g['assessment'];r=create_request(store,origin='agent',operation='search',question=a['question'],reason=a['why_external'],external=True,model=model,max_calls=3,max_images=0)
 g['request_id']=r['id'];seal(store,'research_gate',g)
 return r


def wiki_risk(store,change_id):
 from . import llm_wiki as lw
 c=record(store,'wiki_change',change_id)
 if c['status']!='validated_change_not_applied':raise ValueError('Failed wiki change cannot be governed or applied')
 p=lw.check_packet(store,c['packet_id']);lw.validate(c['content'],p);old=p['base_content'];new=c['content']
 if old is None:return {'kind':'candidate_only','reason':'New topic knowledge remains a candidate until explicitly reviewed'}
 significant=('claims','retired_claims','conflicts','open_questions','unreviewed_scope')
 if all(old[k]==new[k] for k in significant):return {'kind':'routine_auto','reason':'Only title/index links changed; assertions, conditions, conflicts and unknowns unchanged'}
 return {'kind':'review_required','reason':'Claims, conditions, unresolved questions or contradiction judgments changed'}


def review_request(store,source_kind,source_id):
 if source_kind=='wiki_change':
  from . import llm_wiki as lw
  source=record(store,source_kind,source_id);p=lw.check_packet(store,source['packet_id'])
  risk=wiki_risk(store,source_id)
  if risk['kind']=='routine_auto':raise ValueError('Routine metadata change needs no important-change approval')
  comparison={'previous':p['base_content'],'proposed':source['content'],'question':p['question'],'source_scope':p['sources'],
    'reason':risk['reason'],'alternatives':['Keep current page','Retain proposal as unverified candidate','Approve proposed revision'],
    'warning':'Source-string checks are not semantic proof; experimental authority is unchanged.'}
 elif source_kind=='experiment_plan':
  from .plan_memory import checked_plan
  source,packet,bundle=checked_plan(store,source_id);e=source['output']['experiment_plan'];ctx=bundle['context']
  comparison={'reading_gate':packet.get('reading_gate',{'status':'needs_reading'}),'paper_source_gate':packet.get('paper_source_gate'),
    'trial_value_assessment':source['output'].get('trial_value_assessment'),'previous':{'baseline':ctx.get('baseline'),'active_axis':ctx.get('active_axis',ctx.get('current_axis')),'state':'saved_snapshot_not_live_runtime'},
    'proposed':e,'paper_reason':source['output']['paper_assessment'],'observations':e['observation_uses'],
    'missing_prerequisites':e['missing_prerequisites'],'unmeasured_effects':e['unmeasured_effects'],
    'alternatives':[e['baseline_option'],e['simpler_option'],e['no_change_option']],
    'warning':'Approval means acknowledgment of a discussion plan, never training, submission or axis-switch authority.'}
 else:raise ValueError('Unsupported policy review source')
 prior=[r for r in store.all('policy_review') if r['source_kind']==source_kind and r['source_id']==source_id and r['source_sha256']==signature(source)]
 if prior:return prior[0]
 return seal(store,'policy_review',{'id':uid('PR'),'created_at':now(),'source_kind':source_kind,'source_id':source_id,'source_sha256':signature(source),
  'status':'pending_user_review','comparison':comparison,'execution_authority':False,'original_integration_permitted':False})


def decide_review(store,review_id,decision,note):
 r=record(store,'policy_review',review_id)
 if r['status']!='pending_user_review' or decision not in {'approve','hold','reject'} or not note.strip():raise ValueError('Explicit decision and nonempty note required for pending review')
 source=record(store,r['source_kind'],r['source_id'])
 if signature(source)!=r['source_sha256']:raise ValueError('Review source changed; prepare fresh review')
 r.update(status=decision,user_note=note,decided_at=now());return seal(store,'policy_review',r)


def apply_wiki(store,change_id,review_id=None):
 from . import llm_wiki as lw
 risk=wiki_risk(store,change_id)
 if risk['kind']!='routine_auto':
  if review_id is None:return {'status':'pending_user_review','risk':risk,'review':review_request(store,'wiki_change',change_id),'applied':False}
  r=record(store,'policy_review',review_id);c=record(store,'wiki_change',change_id)
  if r['status']!='approve' or r['source_kind']!='wiki_change' or r['source_id']!=change_id or r['source_sha256']!=signature(c):raise ValueError('Current explicit important-change review required')
 return {'status':'applied','risk':risk,'revision':lw.apply(store,change_id),'execution_authority':False}


def alternative_plan(store,gate_id,queries):
 g=record(store,'research_gate',gate_id)
 if g['route'] not in {'request_user_permission','unchanged_need_already_requested'}:raise ValueError('External research is not justified by current gate')
 if not isinstance(queries,list) or not 1<=len(queries)<=3:raise ValueError('Select one to three bounded queries, not an all-paper queue')
 for q in queries:
  require_text(q,('query','reason','transfer_conditions'))
  if q.get('role') not in {'direct','mechanism','analogy'}:raise ValueError('Explain direct relevance, shared mechanism or analogy')
 return seal(store,'alternative_search_plan',{'id':uid('ASP'),'created_at':now(),'gate_id':gate_id,'project_id':g['project_id'],'experiment_question':g['assessment']['question'],
  'queries':deepcopy(queries),'status':'pending_user_review','external_search_performed':False,'out_of_domain_allowed':True,'scope_rule':'Different domains allowed only with explicit connection and transfer conditions','execution_authority':False})


def approve_alternatives(store,key,note):
 p=record(store,'alternative_search_plan',key)
 if p['status']!='pending_user_review' or not note.strip():raise ValueError('User scope approval required')
 from .approval import create_request
 requests=[create_request(store,origin='user',operation='search',question=q['query'],reason=q['reason'],external=True,model='gpt-5.5',max_calls=1,max_images=0,intent=note)['id'] for q in p['queries']]
 p.update(status='approved',request_ids=requests,user_note=note);return seal(store,'alternative_search_plan',p)


def run_alternatives(store,key,transport=None):
 p=record(store,'alternative_search_plan',key)
 if p['status']!='approved':raise ValueError('Alternative queries await user approval')
 from .discovery import discover
 results=[discover(store,rid,query=q['query'],limit=5,transport=transport) for q,rid in zip(p['queries'],p['request_ids'])]
 p.update(status='completed',discovery_ids=[r['id'] for r in results],external_search_performed=True,
  next_action='Select relevant available evidence; unavailable full text stays metadata-only. Hold and request user input if no useful evidence.')
 return seal(store,'alternative_search_plan',p)



def review_markdown(store,key):
 r=record(store,'policy_review',key);c=r['comparison']
 lines=[f"# 사용자 검토 요청 · {r['source_kind']}",'',f"상태: {r['status']}",'- 조사 허가·원문 진실성·실험 실행 승인을 대신하지 않습니다.','', '## 기존 안','']
 old=c['previous']
 if old is None:lines+=['기존 주제 문서 없음. 새 지식 후보입니다.']
 elif 'claims' in old:lines += [old['title']]+[f"- {x['text']} / 조건: {x['conditions']}" for x in old['claims']]
 else:
  baseline=old.get('baseline')
  label=(baseline.get('id') or baseline.get('trial_id') or baseline.get('label') or '식별자 기록 없음') if isinstance(baseline,dict) else baseline or '기록 없음'
  lines += [f"- 기준 모델/비교안: {label}",f"- 기존 축: {old.get('active_axis') or '미확인'}",'- 입력으로 제공된 비교안이며 현재 실행 앱 상태를 조회하지 않았습니다.']
 new=c['proposed'];lines+=['','## 제안된 변경','']
 if 'claims' in new:lines += [f"- {x['text']} / 조건: {x['conditions']}" for x in new['claims']]
 else:
  lines += [new['proposed_change'],'',f"기대 효과 (미측정): {new['expected_benefit']}",'','미완료 조건:']+[f'- {x}' for x in new['missing_prerequisites']]
  lines += ['','논문 판단: '+c['paper_reason']['why']]
 if r['source_kind']=='experiment_plan':
  lines += ['','##  자료 신원과 시험 가치 (적용 가능성과 별도)','',dump({'paper_source_gate':c.get('paper_source_gate'),
     'trial_value_assessment':c.get('trial_value_assessment') or {'status':'historical_needs_policy_recheck'}})]
  gate=c.get('reading_gate',{});lines += ['','## 논문 이해 관문','',gate.get('status','needs_reading')]+['- '+g for g in gate.get('blocking_gaps',[])]
  from .plan_memory import checked_review
  rows=[v for v in store.all('experiment_plan_review') if v['plan_id']==r['source_id'] and v['status']=='completed_discussion_review']
  if rows:lines += ['','## 별도 모델 호출의 비판 검토','', 'keep은 현재 검토 결론 유지이며 실험 실행 승인과 다릅니다.']
  for v in rows:
   try:checked_review(store,v['id']);lines += [f"- [[discussion_reviews/{v['id']}]] · {v['output']['verdict']}: {v['output']['reason']}"]
   except (ValueError,KeyError):lines += ['- 검토 출처가 변경됐습니다. 재검토가 필요합니다.']
 lines += ['','## 선택지','']+[f'- {x}' for x in c['alternatives']]
 lines += ['','## 주의','',c['warning']]
 return '\n'.join(lines)+'\n'



def unavailable_source(store,acquisition_id,alternative_id=None):
    failed=store.get('oa_acquisition',acquisition_id)
    if failed['status']!='failed':raise ValueError('Only a failed acquisition needs recovery')
    plan=record(store,'alternative_search_plan',alternative_id) if alternative_id else None
    if plan is None:action='hold_and_request_user_input'
    elif plan['status']=='approved':action='alternatives_ready_within_user_scope'
    elif plan['status']=='completed':
        discoveries=[store.get('discovery',key) for key in plan['discovery_ids']]
        action='select_alternative_metadata' if any(d.get('returned_candidates',0)>0 for d in discoveries) else 'hold_and_request_user_input'
    else:action='pending_user_scope_review'
    return seal(store,'source_recovery',{'id':uid('SR'),'created_at':now(),'acquisition_id':acquisition_id,'alternative_plan_id':alternative_id,
       'action':action,'original_paper_read':False,'new_knowledge_invented':False,'external_search_performed':False,'execution_authority':False})
