"""Durable literature requests. No training, shell execution or agent integration."""
from copy import deepcopy
from pathlib import Path
import json
import os
from .store import Store,uid,now,dump
from .store import digest
from .insights import signature,require_text

TERMINAL={'completed','completed_reused','no_sources','no_transfer','insufficient_evidence','rejected','held','failed','needs_recovery','needs_recheck'}
REQUIRED=('project_name','question','objective','problem','metric','metric_direction','success_criterion','axis','observations','constraints','execution_conditions')


class ConcurrentUpdate(ValueError):
    pass


class Pause(Exception):
    def __init__(self,status,message):self.status=status;super().__init__(message)


def project_id(name):return 'PJ-'+signature(name.strip().casefold())[:20]


def operation_id(spec):
    # A fresh run ID, attachment list or request key must not reset the same
    # question/context budget. New evidence discovery belongs to that operation.
    fields={k:spec.get(k) for k in REQUIRED}
    fields['project_name']=spec['project_name'].strip().casefold()
    return 'paper-service:'+project_id(spec['project_name'])+':'+signature(fields)[:24]



def project_store(service,run):
    path=(service.root/'projects'/run['project_id']).resolve()
    # The project/database stays inside the declared service root. Extended
    # Windows paths prevent hashed PDF/asset names failing under deep workspaces.
    if os.name=='nt' and not str(path).startswith('\\\\?\\'):
        text=str(path)
        path=Path('\\\\?\\UNC\\'+text[2:] if text.startswith('\\\\') else '\\\\?\\'+text)
    return Store(path)


def missing(spec):
    return [k for k in REQUIRED if k not in spec or spec[k] is None or spec[k]=='' or (k in {'axis','observations','execution_conditions'} and not spec[k])]


def _commit(store,r):
    expected=r.get('record_sha256')
    r=deepcopy(r);r['updated_at']=now();r.pop('record_sha256',None);r['record_sha256']=signature(r)
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        live=db.execute("SELECT payload FROM records WHERE kind='paper_run' AND id=?",(r['id'],)).fetchone()
        if expected is not None and (live is None or json.loads(live[0]).get('record_sha256')!=expected):
            raise ConcurrentUpdate('Run changed concurrently; do not overwrite a newer decision or replay a stage')
        store.put_in(db,'paper_run',r)
    return r


def checked(store,key):
    r=store.get('paper_run',key)
    if signature({k:v for k,v in r.items() if k!='record_sha256'})!=r['record_sha256']:raise ValueError('Run record changed')
    if signature(r['spec'])!=r['spec_sha256']:raise ValueError('Request context changed')
    return r


def start(store,spec,*,intent,request_key=None):
    require_text({'intent':intent},('intent',));require_text(spec,('project_name','question'))
    spec=deepcopy(spec)
    attachments=[]
    for item in spec.get('attachments',[]):
        path=Path(item if isinstance(item,str) else item['path']).resolve()
        if not path.is_file() or path.suffix.lower()!='.pdf':raise ValueError('Explicit existing PDF attachment required')
        sha=digest(path.read_bytes())
        if isinstance(item,dict) and item.get('sha256',sha)!=sha:raise ValueError('Attachment fingerprint differs')
        attachments.append({'path':str(path),'sha256':sha})
    if len(attachments)+len(spec.get('paper_ids',[]))>2:raise ValueError('At most two explicit papers per request')
    spec['attachments']=attachments
    fingerprint=signature(spec)
    if request_key:
        for r in store.all('paper_run'):
            if r.get('request_key')==request_key:
                if r['spec_sha256']!=fingerprint:raise ValueError('Request key reused with different input')
                return checked(store,r['id'])
    for prior in store.all('paper_run'):
        if prior['spec_sha256']==fingerprint:return checked(store,prior['id'])
    key=uid('PR');pid=project_id(spec['project_name'])
    path=store.root/'projects'/pid;path.mkdir(parents=True,exist_ok=True)
    (path/'project.json').write_text(dump({'project_id':pid,'name':spec['project_name'],'cross_project_retrieval':False}),encoding='utf-8')
    todo=missing(spec)
    return _commit(store,{'id':key,'created_at':now(),'project_id':pid,'operation_id':operation_id(spec),
        'spec':deepcopy(spec),'spec_sha256':fingerprint,'intent':intent,'request_key':request_key,
        'stage':'lookup','status':'needs_context' if todo else 'ready','missing_fields':todo,
        'reason':'현재 실험 맥락을 확인해 주세요: '+', '.join(todo) if todo else '기존 지식을 먼저 조회합니다.',
        'external_grant':None,'data':{},'journal':[],'execution_authority':False,'original_integration_permitted':False})


def supply_context(store,key,values,*,note):
    r=checked(store,key);require_text({'note':note},('note',))
    if r['status']!='needs_context' or r['journal']:raise ValueError('Only an unstarted context request can be completed; changed paid scope needs a new run')
    if set(values)-set(r['missing_fields']):raise ValueError('Supply missing fields only; do not overwrite confirmed context')
    r['spec'].update(deepcopy(values));r['spec_sha256']=signature(r['spec']);r['operation_id']=operation_id(r['spec']);r['missing_fields']=missing(r['spec'])
    r.update(status='needs_context' if r['missing_fields'] else 'ready',reason=note)
    return _commit(store,r)


def grant_external(store,key,*,note,model="gpt-5.5"):
    r=checked(store,key);require_text({'note':note},('note',))
    if r['status'] not in {'ready','awaiting_external_approval'}:raise ValueError('Grant only the current pending research scope')
    # This is a trusted user action, never a model decision or runtime callback.
    lookup_sha=None
    if r['data'].get('need_id'):
        need=project_store(store,r).get('need_packet',r['data']['need_id'])
        lookup_sha=signature({'sources':need['sources'],'history':need['historical_context']})
    r['external_grant']={'scope_sha256':r['spec_sha256'],'lookup_scope_sha256':lookup_sha,'note':note,'model':model,'max_papers':2,
        'max_derived_images_per_paper':4,
        'scope':'Supplied experiment context, frozen current-project lookup records, declared attachments and bounded public papers; no extra private sources or experiments.'}
    r.update(status='ready',reason='외부 처리 범위 승인을 기록했습니다. 같은 작업 예산을 유지합니다.')
    return _commit(store,r)


def _claim(store,key):
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        raw=db.execute("SELECT payload FROM records WHERE kind='paper_run' AND id=?",(key,)).fetchone()
        if not raw:raise ValueError('Unknown run')
        r=json.loads(raw[0])
        if r['status']=='running':raise ValueError('Run is already executing; uncertain completion must not be retried')
        if r['status'] not in {'ready','paused'}:return None
        claim={'stage':r['stage'],'status':'started','started_at':now(),'input_sha256':signature({'spec':r['spec_sha256'],'data':r['data']})}
        r['journal'].append(claim);r['status']='running';r.pop('record_sha256',None);r['record_sha256']=signature(r)
        store.put_in(db,'paper_run',r)
    return r


def advance(store,key,runtime,*,max_steps=100):
    if not 1<=max_steps<=100:raise ValueError('Bounded step count required')
    for _ in range(max_steps):
        r=checked(store,key)
        if r['status'] in TERMINAL or r['status'] in {'needs_context','needs_input','awaiting_review','needs_budget','running'}:return r
        if runtime.external(r['stage'],r) and not r['external_grant']:
            r.update(status='awaiting_external_approval',reason='외부 조사·전송 범위를 확인하고 승인해 주세요.');return _commit(store,r)
        if r['status']=='awaiting_external_approval':return r
        if r['external_grant'] and r['external_grant']['scope_sha256']!=r['spec_sha256']:raise ValueError('External grant is stale')
        claimed=_claim(store,key)
        if claimed is None:return checked(store,key)
        r=claimed
        try:
            result=runtime.execute(r['stage'],deepcopy(r))
            require_text(result,('reason',))
            if result.get('stop') not in (None,*TERMINAL,'awaiting_review','needs_input'):raise ValueError('Invalid workflow outcome')
            if not result.get('stop') and not isinstance(result.get('next'),str):raise ValueError('Stage must provide a next step or explicit stopping outcome')
            r['data'].update(deepcopy(result.get('data',{})))
            r['journal'][-1].update(status='completed',finished_at=now(),result=deepcopy(result))
            r.update(status=result.get('stop') or 'ready',stage=result.get('next',r['stage']),reason=result['reason'])
            r=_commit(store,r)
        except ConcurrentUpdate:
            return checked(store,key)
        except Pause as exc:
            r['journal'][-1].update(status='paused_before_effect',reason=str(exc))
            r.update(status=exc.status,reason=str(exc));return _commit(store,r)
        except Exception as exc:
            # No automatic retries: an API/network action may already have happened.
            r['journal'][-1].update(status='failed',error_type=type(exc).__name__,reason=str(exc))
            r.update(status='failed',reason=str(exc));return _commit(store,r)
        except BaseException:
            # Remains running. A second worker cannot replay an ambiguous call.
            raise
        if r['status']!='ready':return r
    r=checked(store,key);r.update(status='paused',reason='단계 제한에서 일시 중단했습니다. 완료된 단계는 반복하지 않습니다.');return _commit(store,r)


def resume(store,key,*,note):
    r=checked(store,key);require_text({'note':note},('note',))
    if r['status'] not in {'paused','needs_budget','needs_input'}:raise ValueError('Cannot resume failed, terminal or uncertain calls automatically')
    if r['status'] in {'needs_budget','needs_input'} and (not r['journal'] or r['journal'][-1]['status']!='paused_before_effect'):
        raise ValueError('A new input scope requires a new run; do not retry paid reading')
    r.update(status='ready',reason=note);return _commit(store,r)


def recover_uncertain(store,key,*,note):
    r=checked(store,key);require_text({'note':note},('note',))
    if r['status']!='running':raise ValueError('Only an uncertain running step needs recovery')
    r.update(status='needs_recovery',reason='중단된 단계의 실제 호출·원장·출력 확인이 필요합니다. 자동 재호출하지 않습니다. '+note)
    return _commit(store,r)


def review(store,key,*,decision,note,runtime):
    r=checked(store,key);require_text({'note':note},('note',))
    if r['status']!='awaiting_review' or decision not in {'approve','hold','reject'}:raise ValueError('Explicit decision on the current review packet required')
    if decision=='approve':runtime.check_review(r)
    r['data']['user_review']={'decision':decision,'note':note,'at':now()}
    r.update(status='ready' if decision=='approve' else ('held' if decision=='hold' else 'rejected'),
        stage='publish' if decision=='approve' else r['stage'],reason=note)
    return _commit(store,r)


def report(store,key,*,budget=None):
    r=checked(store,key);p=store.root/'reports';p.mkdir(exist_ok=True)
    lines=[f"# 논문 요청 {r['id']}",'',f"상태: {r['status']}",f"질문: {r['spec']['question']}",f"판단: {r['reason']}",
        f"지식 공간: {r['project_id']}",f"공유 비용 작업: {r['operation_id']}",'','실험 실행·원래 에이전트 반영 권한은 없습니다.','',
        '| 단계 | 결과 | 이유 |','|---|---|---|']
    for step in r['journal']:
        msg=step.get('result',{}).get('reason',step.get('reason','호출 상태 확인 필요'))
        lines.append('| '+step['stage']+' | '+step['status']+' | '+msg.replace('\n',' ').replace('|','/')+' |')
    spec=r['spec']
    axis=spec.get('axis') or {}
    lines+=['','## 요청에 기록된 실험 조건','',
            '기준 버전: '+str(axis.get('baseline_revision','미확인')),
            '현재 개선축: '+str((axis.get('current_axis') or {}).get('label','미확인')),
            '평가 지표와 방향: '+str(spec.get('metric','미확인'))+' / '+str(spec.get('metric_direction','미확인')),
            '성공 기준: '+str(spec.get('success_criterion','미확인')),
            '', '실행 조건:', '```json',dump(spec.get('execution_conditions',{})),'```']
    for observation in spec.get('observations') or []:
        lines.append('- '+str(observation['statement'])+' · '+str(observation['provenance']))
    if budget is not None:
        policy=budget['policy']
        lines+=['','## API 사용량과 비용','',
                f"요청 약정액 {budget['request_committed_krw']}원 / 기본 한도 {policy['per_request_krw']}원",
                f"KST {budget['day_kst']} 일일 약정액 {budget['daily_committed_krw']}원 / {policy['daily_krw']}원",
                '약정액에는 미정산 호출의 예약액이 포함됩니다.',
                f"전체 원장 미확정 호출 {budget['unknown_calls']}건",
                '', '| 호출 단계 | 상태 | 입력 토큰 | 출력 토큰 | 시간(초) | 추정 비용(원) |', '|---|---|---:|---:|---:|---:|']
        for call in budget['calls']:
            usage=call.get('usage') or {}
            values=(call['stage'],call['status'],usage.get('input_tokens'),usage.get('output_tokens'),call.get('duration_seconds'),call.get('actual_krw'))
            lines.append('| '+' | '.join('미확인' if v is None else str(round(v,2)) if isinstance(v,float) else str(v).replace('|','/') for v in values)+' |')
        if not budget['calls']:
            lines.append('| 호출 없음 | — | — | — | — | — |')
    next_actions={
        'needs_context':'부족한 항목을 보완해 주세요.',
        'awaiting_external_approval':'표시된 외부 처리 범위를 검토해 주세요.',
        'needs_budget':'원장의 사용량과 한도를 확인한 후 재개 여부를 판단해 주세요.',
        'needs_recheck':'현재 실험 맥락을 다시 확인한 뒤 새 요청을 준비해 주세요.',
        'awaiting_review':'원문 근거와 변경 전후를 보고 승인·보류·거절을 결정해 주세요.',
        'needs_recovery':'중단된 호출의 완료 여부와 비용 원장을 확인해 주세요.',
    }
    if r['status'] in next_actions:
        lines+=['',next_actions[r['status']]]
    card=r['data'].get('review_card')
    if card:
        change=card['declared_change'];plan=card['plan']
        lines+=['','## 사용자가 검토할 변경안','',f"논문: {card['paper']['filename']} ({card['paper']['id']})",card['idea']['title'],
            f"변경 요소: {change['target_element']}",'','변경 전:','```json',dump(change['before']),'```','변경 후:','```json',dump(change['after']),'```',
            '고정 요소: '+', '.join(change['fixed_element_ids']),'', '계획: '+plan['proposed_change'],'비교: '+plan['comparison'],
            '성공 조건: '+plan['success_rule'],'기각 조건: '+plan['reject_rule'],'미확인 전제: '+', '.join(plan['missing_prerequisites']),
            '독립 검토: '+card['independent_review']['verdict']+' · '+card['independent_review']['reason'],'','## 실제 논문 근거','']
        for basis in card['source_evidence']:lines += [f"p.{basis['page']} · {basis['evidence_id']}",'> '+basis['quote'].replace('\n','\n> '),'']
        applicability=card['paper_assessment']
        value=card['trial_value']
        lines+=['## 적용 가능성과 시험 가치','',
                f"논문 적용 판단 — {applicability['decision']} · {applicability['why']}",
                f"시험 가치 — {value['decision']} · {value['reason']}",
                '새로 확인할 점 — '+value['information_gain'],
                '기존 시도와의 차이 — '+value['prior_attempts'],'']
        lines+=['## 제안된 위키 주장','']
        for claim in card['wiki_content']['claims']:lines += [f"- [{claim['kind']}] {claim['text']}",'  적용 조건: '+claim['conditions']]
        lines+=['','이 검토는 논의안/지식 변경에 관한 것이며 실험 실행 승인이 아닙니다.']
    lines+=['','## 근거와 결과','', '```json',dump(r['data']),'```']
    path=p/(key+'.md');path.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    from .round_memory import bind_knowledge,index_project
    project=project_store(store,r)
    note={'id':'PRS-'+r['id'],'project_id':r['project_id'],'request_id':r['id'],'question':r['spec']['question'],
        'status':r['status'],'reason':r['reason'],'operation_id':r['operation_id'],'report':str(path),
        'artifacts':{k:deepcopy(r['data'][k]) for k in ('papers','plan_id','plan_review_id','wiki_change_id','wiki_revision_id','next_round_context_id') if k in r['data']},
        'empirical_effect':'not_measured','execution_authority':False}
    if r['status'] in TERMINAL:
        project.put('paper_request_summary',note);bind_knowledge(project,r['project_id'],'paper_request_summary',note['id']);index_project(project,r['project_id'])
    from .wiki import export_wiki
    export_wiki(project,project.root/'vault')
    return {'run':r,'report':str(path),'project_path':str(store.root/'projects'/r['project_id'])}
