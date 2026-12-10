"""Render measured artifacts from the isolated continuation; never runs models or training."""
from pathlib import Path
import json
from research_knowledge.store import Store,dump
from research_knowledge.telemetry import usage_report
ROOT=Path(__file__).resolve().parents[1]
RUN='bike-completion-20261027';out=ROOT/'output'/RUN
store=Store(ROOT/'data'/RUN)

def load(name):
    p=out/name
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else None

def val(v):return '집계되지 않음' if v is None else str(v)
def status(v):return {'analyzed_unverified':'출처·구조 검사 통과 / 의미·사람 검토 대기','failed':'검증 거절 / 실행 보류','completed':'완료'}.get(v,v)

a=load('effective-analysis.json') or load('analysis.json');t=load('critique.json');r=load('audit-result.json');u=usage_report(store,experiment_id=RUN)
lines=['# Bike Sharing 논문 기능: 격리 검증 결과','',
       '기존 에이전트와 제출을 연결하지 않고 논문 분석 → 비판 검토 → 데이터 사본 비교를 확인하는 사례입니다. 토큰 효율화는 수행하지 않았습니다.','',
       '| 단계 | 상태 |','|---|---|',
       f"| 전체 본문·그림 3장 분석 | {status(a['status']) if a else '미실행/진행 중'} |",
       f"| 비판 검토 | {status(t['status']) if t else '미실행'} |",
       f"| 실제 데이터 격리 학습 | {status(r['status']) if r else '미실행'} |",'']
if a:
    c=a.get('coverage',{})
    lines += ['## 분석 범위','',f"PDF {c.get('pdf_pages')}페이지, 원문 {c.get('extracted_blocks_fully_supplied')}/{c.get('extracted_source_blocks')}블록, native 원문 {c.get('native_chars_fully_supplied')}/{c.get('native_source_chars')}자.",
              f"그림 입력 페이지: {c.get('visual_pages_supplied')}. 범위는 입력 전달 기록이며 의미 정확성이나 수학적 증명 검증을 뜻하지 않습니다.",'']
    if a.get('failure_diagnostic'):
        lines += ['검증 거절 사유: `'+dump(a['failure_diagnostic'])+'`','']
    rv=load('local-revalidation.json')
    if rv:
        lines += ['## 인용 검증과 로컬 재검토','',f"최초 응답 주장 {rv['original_claims']}개 중 {rv['retained_claims']}개를 유지했습니다. 정확한 원문 일치로 출처 {len(rv['source_corrections'])}건을 정정하고, 단일 출처에서 확인되지 않은 주장 {len(rv['rejected_claims'])}건을 제외했습니다. 인용 문구는 변경하지 않았으며 원래 실패 기록과 거절 사유를 보존했습니다. 추가 API 호출은 0회입니다.",'']
    review=a.get('paper_review')
    if review:
        lines += ['## 어떤 논문이고 무엇을 지식으로 정리했나','',
                  'Bergmeir·Hyndman·Koo의 *A Note on the Validity of Cross-Validation for Evaluating Time Series Prediction*, Monash Working Paper 10/15 (2015). 2018년 저널판과 버전을 구분합니다.','',
                  '다음은 모델의 출처 연결 분석이며 사람의 원문 검토나 재현 검증으로 승인된 사실은 아닙니다.','']
        for key,label in [('research_question','질문'),('method_summary','방법'),('main_findings','결론'),('applicability_limits','적용 한계')]:
            lines += [f"**{label}**: {review[key]}",'']
        lines += ['### 논문 주장과 적용 해석','']
        for claim in a['claims']:
            e=store.get('evidence',claim['evidence_id'])
            lines += [f"- {claim['id']} · PDF {e['page']}페이지: {claim['text']} 적용 조건: {claim.get('conditions','')}" ]
        lines += ['','위 주장은 원문 인용 존재와 구조 검사를 통과했어도 의미 검증·사람 검토가 끝난 상태는 아닙니다.','']
        for item in a.get('application_interpretations',[]):
            lines += [f"- 사례 해석: {item['text']} 불확실성: {item['uncertainty']}" ]
        lines += ['','### 그림 분석','']
        for item in a.get('visual_observations',[]):
            e=store.get('evidence',item['evidence_id'])
            lines += [f"- PDF {e['page']}페이지: {item['interpretation']}" ]
        lines += ['','그림 해석은 모델 관찰이며 사람이 검증한 정량 결과가 아닙니다.','']
        if review.get('unreviewed_components'):
            lines += ['미확인 요소: '+' / '.join(review['unreviewed_components']),'']
disposition=load('review-disposition.json')
if disposition:
    lines += ['## 비판 검토에서 멈춘 이유','',
              '**실제 학습은 보류했습니다.** 응답은 accepted claim 25개를 모두 검토했지만 허용되지 않은 별도 ID 2개를 같은 배열에 포함했습니다. 또한 차단 사유를 나열하면서 standalone_audit_safe=true를 반환해 실행 검증을 통과하지 못했습니다.','',
              '모델 입력에 가설의 실제 내용 대신 ID만 전달된 구현 누락도 발견했습니다. 전체 가설 레코드를 전달하고 허용된 주장 ID와 검토 개수를 schema로 제한하도록 수정했습니다. 이 수정은 로컬 테스트로 검증했으며 추가 유료 호출은 하지 않았습니다.','',
              '인용 존재는 의미 충실성을 보장하지 않습니다. 비판 응답에서 다음 과도한 주장 경고가 확인돼 위키에도 표시했습니다.','']
    for finding in disposition['model_non_supported_findings']:
        lines += [f"- {finding['claim_id']}: {finding['reason']}"]
    lines += ['', '차단 사유와 안전 플래그의 모순을 무시하거나 검토 통과로 바꾸지 않았습니다. 원래 실패 검토·생성 응답·로컬 보류 판단을 각각 보존했습니다.','',
              '[보류 판단 원장](review-disposition.json)','']
if t and t.get('output'):
    o=t['output'];s=o['assessment']
    lines += ['## 계획을 억지로 따르지 않는 검토','',f"판정: **{s['decision']}**, 축 처리 제안: **{s['axis_action']}**. 원래 에이전트의 축을 실제 변경하지 않습니다.",'']
    for key,value in s.items():
        if key not in ('decision','axis_action','alternatives'):
            lines += [f'- {key}: {value}']
    lines += ['', '대안: '+dump(s.get('alternatives',{})),'',
              '차단 사항: '+(' / '.join(o['blocking_issues']) if o['blocking_issues'] else '검토 출력상 없음'),'',
              '추가 읽기 필요: '+(' / '.join(o['additional_reading_required']) if o['additional_reading_required'] else '검토 출력상 없음'),'',
              '모델 비판 검토도 사람의 원문 승인과 구분합니다. 추가 읽기 필요는 새 검색의 자동 승인이 아닙니다.','']
if r and r.get('fold_results'):
    lines += ['## 실제 격리 비교','',
              '동일 특징·모델·seed에서 시간 가중치 두 후보만 비교했습니다. RMSLE는 작을수록 좋습니다. Δ는 tail−linear로, 음수면 tail이 유리합니다.','',
              '| 분할 | 학습/검증 행 | linear | tail | Δ |','|---|---:|---:|---:|---:|']
    for row in r['fold_results']:
        sc=row['scores'];l=sc['linear_ramp_0.6_1.4']['rmsle'];tail=sc['tail30_boost2']['rmsle']
        lines += [f"| {row['name']} | {row['n_train']}/{row['n_valid']} | {l:.6f} | {tail:.6f} | {tail-l:+.6f} |"]
    lines += ['',f"실행 시간: {r.get('elapsed_seconds')}초. 입력 사본 보존: {r.get('input_copy_unchanged')}.",'',
              '월별 16~19일은 정답이 있는 대리 구간이며 실제 테스트의 20일~월말을 재현하지 않습니다. 월별 학습 이력은 겹치며 seed 1개입니다. 통계적 유의성·제출 성능·논문 기능의 인과적 개선 효과를 입증하지 않습니다.','',
              '관찰 환류: '+dump(r.get('learning',{})),'']
lines += ['## 토큰·시간·비용','',
          f"실제 새 API 호출 {u['provider_calls']}/2회. 입력 {val(u['tokens']['input_tokens'])}, 출력 {val(u['tokens']['output_tokens'])}, 총 {val(u['tokens']['total_tokens'])}토큰.",
          f"추정 비용 {val(u['cost']['estimated_usd'])} USD, 알려진 소계 {u['cost']['known_subtotal_usd']} USD, 미집계 호출 {u['cost']['unknown_cost_calls']}회. 공개 단가에 따른 추정이며 청구 확정액이 아닙니다.",
          '이전 실행의 성공/실패 비용은 이번 새 실험 합계에 포함하지 않습니다. 추론 토큰은 출력에 포함되며 중복 합산하지 않습니다.','',
          '| 단계 | 상태 | 입력/출력 | 클라이언트 경과 초 | 추정 USD |','|---|---|---:|---:|---:|']
for c in u['calls']:
    lines += [f"| {c['stage']} | {c['status']} | {val(c['usage']['input_tokens'])}/{val(c['usage']['output_tokens'])} | {val(c.get('duration_seconds'))} | {val(c['cost'].get('estimated_usd'))} |"]
lines += ['', '최종 전체 회귀 테스트: **149개 통과**, 실패 0·오류 0 (`output/completion-final-tests.xml`). 이는 실제 분석의 의미 정확성이나 성능 개선을 입증하는 결과가 아닙니다.', '', '현재 실제 학습 결과 파일은 없습니다. 승인한 2회 호출은 모두 사용했습니다. 다음 단계는 보완한 비판 검토의 유료 재검증이며 별도 승인 범위가 필요합니다.', '', '시간은 네트워크·호스트 대기 등을 포함한 클라이언트 경과이며 서버 처리 시간과 구분합니다.','',
          '## 격리와 검토 가능한 근거','']
for stage in ('analysis','critique','audit'):
    iso=load(stage+'-isolation.json')
    if iso:lines += [f"- {stage}: 원본 {iso['original_files_checked']}파일 해시 동일 = {iso['unchanged']}."]
lines += ['- 원래 에이전트 연결·제출·개선 축/사용자 인사이트 적용은 수행하지 않았습니다.',
          '- [분석 후보](effective-analysis.json) · [원래 실패 분석](analysis.json) · [로컬 재검토 이력](local-revalidation.json) · [비판 검토 실패 기록](critique.json)',
          '- [사용량](usage.json) · [정확한 실험 설계](protocol.json) · [범위 승인](authorization.json)',
          '- [Obsidian 지식 폴더](../../vault-bike-completion-20261027/README.md)','']
(out/'report.ko.md').write_text('\n'.join(lines),encoding='utf-8')
print(str(out/'report.ko.md'))
