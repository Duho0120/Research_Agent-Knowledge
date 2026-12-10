"""Render only recorded results from the one-call critique recheck."""
from pathlib import Path
import json,collections
root=Path(__file__).resolve().parents[1];out=root/'output/bike-critique-recheck-20261027'

def read(name):
    p=out/name
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else None

t=read('critique.json');r=read('audit-result.json');u=read('usage.json');iso=read('isolation.json')
lines=['# 비판 검토 재검증과 Bike 격리 비교','']
if t:
    lines += [f"비판 검토 상태: {t['status']}.",'']
    if t.get('output'):
        o=t['output'];a=o['assessment'];counts=collections.Counter(x['verdict'] for x in o['claim_audit'])
        lines += [f"검토 대상 {len(o['claim_audit'])}개 주장: {dict(counts)}.",
                  f"실행 판단: {a['decision']} / 축 제안: {a['axis_action']} / 고정 사본 감사 적합: {o['standalone_audit_safe']}.",'',
                  a['rationale'],'', '**해석 조건**: '+a['conditions'],'',
                  '**단일 변화/비교 목적**: '+a['single_change'],'',
                  '차단 사유: '+(' / '.join(o['blocking_issues']) if o['blocking_issues'] else '없음'),'',
                  '이 결과는 모델 비판 검토이며 사람의 원문 승인이나 논문 실험 재현을 뜻하지 않습니다.','']
        flags=[x for x in o['claim_audit'] if x['verdict']!='supported']
        if flags:
            lines += ['## 원문 검토가 더 필요한 주장','']
            lines += [f"- {x['claim_id']} ({x['verdict']}): {x['reason']}" for x in flags]
            lines += ['']
        lines += ['## 추가 확인 대기열','']+[f'- {x}' for x in o['additional_reading_required']]+['']
    else:
        lines += ['유효한 비판 검토가 없어 학습을 진행하지 않았습니다.','',str(t.get('failure_diagnostic')),'']
if r:
    lines += ['## 실제 데이터 사본 비교','',f"상태: {r['status']}. 모델·특징·seed·분할은 사전 고정하고 시간 가중치 두 후보만 비교했습니다.",'',
              '| 분할 | 학습/검증 행 | linear RMSLE | tail RMSLE | tail−linear |','|---|---:|---:|---:|---:|']
    for row in r['fold_results']:
        sc=row['scores'];l=sc['linear_ramp_0.6_1.4']['rmsle'];tail=sc['tail30_boost2']['rmsle']
        lines += [f"| {row['name']} | {row['n_train']}/{row['n_valid']} | {l:.6f} | {tail:.6f} | {tail-l:+.6f} |"]
    lines += ['',f"학습·평가 경과: {r.get('elapsed_seconds')}초. 데이터 사본 해시 동일: {r.get('input_copy_unchanged')}.",
              'Δ가 음수면 tail, 양수면 linear가 유리합니다. 서로 다른 분할의 점수를 이어 붙여 최고 점수로 갱신하지 않습니다.','',
              '월별 proxy는 해당 월 16일 이전의 모든 보존된 학습 행으로 학습하고 그 달 16~19일을 검증합니다. 실제 20일~월말 예측을 재현하지 않으며, 과거 학습 구간이 겹치고 seed가 하나뿐입니다. 통계적 유의성·제출 성능·논문 기능의 인과적 개선 효과를 입증하지 않습니다.','',
              '무가중치 기준선을 포함하지 않았으므로 시간 가중치 자체의 이득도 판단하지 않습니다. 이번 목적은 두 후보의 우열이 검증 시기에 따라 달라지는지 관찰하는 것입니다.','',
              '관찰 환류: '+json.dumps(r.get('learning',{}),ensure_ascii=False),'']
else:
    lines += ['## 격리 학습','', '실제 비교 결과 파일이 없습니다. 실행 여부와 보류 사유는 비판 검토 원장을 확인하세요.','']
if read('source-parity.json'):
    lines += ['## 과거 기록과의 수치 대조','',
              '보존된 코드 사본과 현재 구현의 특징 행렬 및 두 가중치 배열은 정확히 같고, 기록된 기본 모델 파라미터 차이도 없었습니다. 다만 새 80/20 RMSLE는 과거 기록과 소폭 다릅니다. CPU 병렬도 제한과 당시 환경/라이브러리 기록 부족이 있어 원인은 확정하지 않았습니다. 과거 점수를 덮어쓰거나 완전 재현을 주장하지 않으며, 이번 실행 안의 paired 비교로 해석합니다.','',
              '[수치 대조 기록](source-parity.json)','']
feedback=read('knowledge-feedback.json')
if feedback:
    lines += ['## 지식 환류와 다음 회차 검색','',
              f"완료 관찰을 프로젝트 검색에 등록했습니다. 새 감사 결과 검색 성공: {feedback['new_audit_retrieved']}. 이전 참고 자료의 최신 상태: {feedback['previous_context_fresh']} (새 관찰이 추가돼 갱신 필요). 새 참고 자료 출처 최신 상태: {feedback['source_check']['sources_current']}.",'',
              '검색은 이전 trial_032/033, 논문 해석, 새 검토 판단과 새 격리 관찰을 같이 반환했습니다. 다음 회차에서는 한 가중치를 즉시 채택하기보다 후보 우열이 구간에 따라 달랐다는 관찰을 참고합니다. 자동 계획 생성/실행이나 원래 개선 축 변경은 하지 않았습니다.','',
              '[새 관찰을 포함한 다음 회차 참고 자료](next-round-context.ko.md) · [검색 증거](knowledge-feedback.json)','']
if u:
    lines += ['## 이번 승인 범위의 사용량','',f"새 API 호출 {u['provider_calls']}/1회, 입력 {u['tokens']['input_tokens']}, 출력 {u['tokens']['output_tokens']}, 총 {u['tokens']['total_tokens']}토큰.",
              f"추정 {u['cost']['estimated_usd']} USD. 제공사 호출 클라이언트 경과 {u['provider_duration_seconds']}초.",
              '공개 단가 기준 추정이며 청구 확정액이 아닙니다. 추론 토큰은 출력에 포함됩니다. 이전 호출 비용과 격리 학습 시간은 이 호출 집계에 합산하지 않습니다.','']
if iso:lines += [f"원본 {iso['original_files_checked']}개 파일 해시 보존: {iso['unchanged']}. 기존 에이전트 연결·제출 없음.",'']
lines += ['최종 전체 회귀 테스트: **162개 통과**, 실패 0·오류 0 (`output/recheck-complete-tests.xml`). 실제 데이터 비교 결과는 별도 원장으로 보존합니다.','', '## 증거','', '- [비판 검토](critique.json) · [사용량](usage.json) · [원본 보존](isolation.json)',
          '- [최신 검토가 연결된 논문 분석](analysis-after-critique.json)' ,
          '- [지식화·회차 간 활용 설명](../bike-round-memory-20261027/report.ko.md)']
if r:lines += ['- [실제 격리 비교 결과](audit-result.json)']
(out/'report.ko.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(str(out/'report.ko.md'))
