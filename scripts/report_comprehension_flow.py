"""Produce a readable staged audit from finalized test and demo artifacts."""
from pathlib import Path
from xml.etree import ElementTree as ET
import json
from decimal import Decimal
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'output/comprehension-flow-20261101'

def main():
 suite=ET.parse(OUT/'full-tests.xml').getroot().find('testsuite')
 if int(suite.attrib['failures']) or int(suite.attrib['errors']):raise ValueError('Do not report passing tests with failures')
 q=json.loads((OUT/'step1-budget-hold.json').read_text(encoding='utf-8'));demo=json.loads((OUT/'demo-verified/synthetic-demo-result.json').read_text(encoding='utf-8'))
 focused=ET.parse(OUT/'focused-tests.xml').getroot().find('testsuite');minimum=Decimal(q['budget']['request_committed_krw'])+Decimal(q['maximum_reserved_krw'])
 result={'implementation_and_local_validation':'completed','real_whole_context_llm_validation':'not_called_budget_and_input_hold',
  'full_tests':dict(suite.attrib),'focused_tests':dict(focused.attrib),'real_new_api_calls':0,'real_new_paper_api_tokens':0,
  'real_new_paper_api_cost_krw':'0','previous_same_request_cost_krw':q['budget']['request_committed_krw'],
  'quote':q,'synthetic_cases':demo['cases'],'original_agent_connected':False,'real_experiment_executed':False,
  'pending_user_decisions':['Keep 700-KRW policy or explicitly grant a one-call 1600-KRW total request / 110000-byte exception; not applied']}
 (OUT/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
 lines=['# 논문 기능 5단계 구현·검증 결과','',
 '**신규 독해·적용 경로의 구현과 로컬 검증을 마쳤습니다. 실제 확보한 논문의 전체 맥락 LLM 분석은 호출 전 예산·입력 검사에서 보류했습니다.**',
 '합성 시연 결과를 실제 논문 독해 품질이나 실험 성능 개선 결과로 해석하면 안 됩니다.','',
 f"- 전체 회귀: **{suite.attrib['tests']} passed**, 오류 {suite.attrib['errors']}, 실패 {suite.attrib['failures']}, 건너뜀 {suite.attrib['skipped']}.",
 f"- 새 경로 집중 검증: **{focused.attrib['tests']} passed**.",
 '- 이번 추가 실제 논문 API 호출·토큰·비용: 0회·0토큰·0원. 기존 검색·선별 비용 317.65원은 그대로 남아 있습니다.',
 '- 기존 Research_Agent와 Final_Project의 코드·실험·연결·제출은 변경하지 않았습니다.','',
 '## 1. 전체 맥락 확인','',
 '문제·방법·결과·가정·한계·그림/표를 정확한 원문 인용에 연결하는 맥락 지도를 구현했습니다. 전달 범위와 모델 판단을 구분하며, 원문/그림/출력이 바뀌면 재검토합니다.',
 '- 실제 VERICITE 7쪽·177개 원문 블록·26,720자를 준비했습니다. 실제 의미 분석 결과는 아직 없습니다.',
 '- [실제 원문 준비와 호출 전 검사](step1-real-source.ko.md)',
 '- [전체 맥락 지도 형식의 합성 예시](demo-verified/step1-context-demo.ko.md)','',
 '## 2. 질문별 심화 독해','',
 '기법의 작동 원리·가정·과제 차이·반박 근거·비교·기각 기준을 기록합니다. 전체 맥락에서 필요한 그림을 지정했는데 첨부/확인을 생략하면 적용 관문을 통과하지 못합니다.',
 '- 통제된 스캔 PDF에서 실제 로컬 OCR 엔진을 실행하고 그 텍스트가 전체 맥락 입력에 포함되는지 검사했습니다. 일반 OCR 정확도나 수식·수치 정확도 검증은 아닙니다.',
 '- Vision은 자산 첨부·해시·필수 그림 누락 차단을 테스트 모델로 검증했습니다. 이번 실제 Vision API 의미 판단은 미실행입니다.',
 '- [심화 독해 형식의 합성 예시](demo-verified/step2-deep-demo.ko.md)','',
 '## 3. 실험 계획과 별도 비판 검토','',
 '논문 기법을 적용하는 현재 계획 경로는 전체 맥락·심화 독해 관문을 통과해야 합니다. 계획 작성과 검토에는 맥락 지도의 원문 근거도 직접 제공합니다. 기존 관찰이 제안한 대안과 논문이 허용하는 기법을 구분합니다.',
 '- 합성 사례에서 충분한 근거만 propose로 넘어갔습니다. 부족·상충·적용 불가 사례는 hold로 남았습니다.',
 '- keep은 제안 또는 보류 결론 유지이며 실행 허가가 아닙니다.',
 '- [계획 예시](demo-verified/step3-plan-demo.ko.md) · [비판 검토 예시](demo-verified/step3-critical-review-demo.ko.md) · [사용자 검토 문서 예시](demo-verified/step3-user-review-demo.ko.md)','',
 '## 4. 위키·Obsidian·다음 회차 RAG','',
 '맥락 지도와 심화 독해는 파생 해석 유형으로 저장합니다. 원문 진술과 실험 관찰로 바꾸지 않습니다. 새 주제/중요 위키 변경은 사용자 검토 대기이며, Obsidian으로 읽기 뷰를 내보냅니다.',
 '- 시연의 위키 변경안은 적용하지 않았습니다. 실제 사용자에게 합성 지식을 채택해 달라는 요청이 아닙니다.',
 '- 다음 회차는 맥락 지도·심화 독해·계획·검토·미실행 기록을 5개 검색 결과로 조회했고 추가 API 호출은 없었습니다.',
 '- 명시적인 합성 사용자 승인 뒤 활성 위키 RAG 검색과, 원문 변경 뒤 관련 지식 제외도 자동 테스트에서 확인했습니다.',
 '- [위키 변경 검토 형식](demo-verified/step4-wiki-review.ko.md) · [다음 회차 재사용 결과](step4-next-round.ko.md) · [Obsidian 시연 뷰](demo-verified/synthetic-vault/README.md)','',
 '## 5. 격리된 전체 검증','',
 '예측·이미지·화학 측정·인용 평가 맥락으로 구조를 확인했습니다. 주제별 실제 연구 품질을 검증한 것은 아닙니다.','',
 '| 합성 사례 | 적용 관문 | 계획 |','|---|---|---|']
 for r in demo['cases']:lines += [f"| {r['case']} | {r['gate']['status']} | {r['plan_decision']} |"]
 lines += ['','- [전체 시연 결과](demo-verified/step5-synthetic-results.ko.md) · [전체 회귀 XML](full-tests.xml) · [새 경로 집중 XML](focused-tests.xml)','',
 '## 지금 필요한 사용자 결정','',
 '**실제 전체 맥락 분석 1회의 예산·입력 상한 예외 여부 한 가지입니다.**',
 f"- 현재 호출 입력 {q['input_bytes']:,} bytes, 선언 상한 {q['input_byte_limit']:,} bytes.",
 f"- 최대 예약 추정액 {q['maximum_reserved_krw']}원, 동일 요청 잔액 {q['remaining_request_krw']}원.",
 f'- 기존 사용액과 이번 호출 최대 예약액 합계는 {minimum}원입니다. 최대 예약액은 실제 청구액 예상치가 아닌 보수적 사전 상한입니다.',
 '- 선택 A: 건당 700원 정책 유지. 실제 본문 모델 분석은 보류하고 구현·로컬 검증 결과를 먼저 검토합니다.',
 '- 선택 B: 이 요청의 전체 맥락 분석 1회에만 총 요청 한도 1,600원(기존 317.65원 포함), 입력 110,000 bytes, 출력 2,400토큰 예외를 허용합니다. 일 한도 5,000원과 자동 재시도 없음은 유지합니다.',
 '- 선택 B도 이후 심화 독해·계획·검토 호출 전체를 허용하거나 그 비용을 보장하는 범위는 아닙니다. 이 예외는 아직 적용하지 않았습니다.',
 '- 시연 계획/위키의 채택이나 기존 에이전트 연결을 지금 승인할 필요는 없습니다. 실제 모델 결과가 나온 뒤 검토할 사항입니다.','',
 '## 남은 검증','',
 '- 실제 고비용 모델이 전체 논리와 적용 조건을 정확히 읽는지 확인하기.',
 '- 그 결과를 기반으로 실제 심화 독해·아이디어·계획·위키 갱신을 검증하기. 매 단계 같은 요청 예산으로 견적을 확인합니다.',
 '- 실제 실험 성능 개선 검증과 기존 에이전트 연결은 이번 결과에 포함하지 않았습니다.','',
 '[구현 문서](../../docs/reading_context_gate.md) · [결정 선택지 JSON](decision-points.json)']
 (OUT/'README.ko.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
 print(json.dumps({'full_tests':suite.attrib['tests'],'focused_tests':focused.attrib['tests'],'report':str(OUT/'README.ko.md'),'actual_new_api_calls':0},ensure_ascii=False))
if __name__=='__main__':main()
