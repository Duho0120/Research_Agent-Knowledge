# 논문 기능 운영 정책

2026-11-01 · 기존 연구 에이전트에 연결하지 않은 독립 CLI/저장 계약입니다.

## 실제 기본 설정

요청당 **700원**, 한국 시간 하루 **5,000원**. 1건은 논문 한 편이 아니라 하나의 실험 질문에 대한 탐색·분석·위키 갱신·검토·임베딩 작업 전체입니다. 같은 작업은 모든 단계에서 같은 operation ID를 사용해야 합니다.

원화 예산 환산은 현재 1달러=2,000원이라는 보수적 가정이며 실제 환율/청구 확정액이 아닙니다. 설정에서 바꿀 수 있습니다. 비용은 요청의 전체 기간과 KST 일자별로 합산합니다. 자정이 지나도 같은 요청의 700원이 초기화되지 않습니다. 실패한 호출과 임베딩도 실제 보고된 비용에 포함합니다.

호출 전 전체 입력 크기와 최대 출력 비용으로 예약합니다. 남은 예산으로 다음 호출을 감당할 수 없으면 호출 전에 멈춥니다. 본문을 임의로 자르거나 모델을 바꾸거나 예산을 올리지 않습니다. 사용량이 누락되면 새 호출을 막습니다. 한도의 80% 도달 상태도 조회할 수 있습니다.

따라서 실제 결과는 저렴할 것 같아도 최대 예상 비용이 남은 한도를 넘으면 차단될 수 있습니다. 사용자가 더 작은 읽기 범위를 명시적으로 선택하거나, 예산을 명시적으로 조정해야 합니다. 이는 토큰 효율화가 아니라 예산 통제입니다.

```powershell
.\.venv\Scripts\python -m research_knowledge paper-policy
.\.venv\Scripts\python -m research_knowledge paper-policy --per-request-krw 700 --daily-krw 5000
.\.venv\Scripts\python -m research_knowledge --operation my-project:question-001 paper-budget
# 전 단계에 같은 ID를 사용. root 옵션은 하위 명령 앞에 위치합니다.
.\.venv\Scripts\python -m research_knowledge --operation my-project:question-001 --data data/case wiki-generate WPK-ID --request R-ID --local-app-data C:\Users\USER\ResearchAgent --credential-source environment
```

기본 공유 원장은 data/policy-ledger에 있습니다. 지식 저장 폴더가 달라도 이 원장을 공유합니다. --policy-ledger는 격리 테스트용으로 경로를 지정할 수 있지만 실제 에이전트 통합에서는 경로를 고정해야 합니다. 하루 한도는 이 기능이 기록한 API 작업의 합계이며, 다른 앱/직접 SDK 호출의 전체 계정 사용량까지 보장하지 않습니다.

오늘 파악된 이전 문헌 기능 API 5회는 중복 없이 가져와 누적 약 492.41원으로 반영했습니다. 새 비용을 만든 것은 아니며 원래 기록은 보존합니다. 과거 검증 스크립트의 독립 USD 예산은 역사적 재현 경로이며 새 운영 진입점으로 노출하지 않습니다. 저수준 라이브러리를 직접 사용하는 신뢰된 호출자도 PaperBudget/PolicyProvider를 전달해야 합니다.

## 드물게 사용할 조사 판단

research-need는 구조화된 현재 질문·목표·지식 버전·실험 상태 버전과 판단 입력을 받습니다. 원시 로그를 LLM이 자동 이해했다는 뜻은 아닙니다. 현재 과제 정보를 공급할 기존 에이전트 어댑터는 아직 연결하지 않았습니다.

- 상태 미확인 → 상태 확인 우선.
- 기존 지식을 아직 확인하지 않음 → 내부 검색 우선.
- 지식 충분 → 기존 지식 재사용.
- 통제 비교로 답할 수 있음 → 직접 비교 필요로 분리. 실험을 자동 실행하지 않음.
- 외부 문헌이 필요한 이유 없음 → 조사 근거 부족.
- 외부 문헌 필요성이 남음 → 사용자 승인 요청 생성 가능.
- 같은 질문·목표·지식 버전·실험 상태에서 이미 요청함 → 승인 대기/거절 뒤 반복 요청 억제.

몇 회차마다 실행하는 규칙이나 분야별 점수 기준은 없습니다. 새로운 근거·상태가 생기면 버전을 갱신해 필요성을 다시 판단합니다. 사용자의 명시적 조사 지시는 신뢰된 사용자 승인 경로로 처리할 수 있습니다.

```powershell
.\.venv\Scripts\python -m research_knowledge --data data/case research-need --assessment assessment.json
.\.venv\Scripts\python -m research_knowledge --data data/case research-permission RG-ID
```

이 요청은 pending이며 검색·유료 호출은 수행하지 않습니다. 기존 앱의 알림창으로 실제 통지하는 기능은 아직 연결하지 않았습니다.

## 위키 변경과 실험안 검토

wiki-apply는 운영 정책을 거칩니다. 제목/링크 정리처럼 기존 주장·조건·상충·미확인 질문이 그대로인 변경은 자동 반영합니다. 새 주제와 주장·조건·상충 판단 변경은 미검증 후보 또는 사용자 검토 대상으로 남깁니다. 중요한 변경은 사용자 승인 전 활성 위키에 적용하지 않습니다.

```powershell
.\.venv\Scripts\python -m research_knowledge --data data/case wiki-apply WC-ID
# 중요 변경이면 PR-ID와 pending_user_review 반환, applied=false
.\.venv\Scripts\python -m research_knowledge --data data/case policy-review-show PR-ID --output review.md
.\.venv\Scripts\python -m research_knowledge --data data/case policy-review PR-ID --decision approve --note "사용자: 근거·조건·변경 비교 확인"
.\.venv\Scripts\python -m research_knowledge --data data/case wiki-apply WC-ID --review PR-ID
```

hold/reject는 적용을 허용하지 않습니다. 승인한 변경안과 다른 내용이나 바뀐 원문·위키 버전은 적용 시 다시 차단합니다. 저수준 llm_wiki.apply는 신뢰된 내부 적용 primitive로 보존되며 에이전트에는 운영 정책을 거친 apply_wiki/CLI만 노출해야 합니다. 이 CLI를 다중 사용자 인증 시스템으로 주장하지 않습니다.

새 experiment_plan 생성이 propose로 통과하면 기존 기준/축, 제안 변경, 논문 판단, 과거 관찰, 기대 효과, 미완료 조건, 기존 유지·단순 대안을 담은 policy_review를 자동 생성합니다. 기존 축이 미확인이면 그렇게 표시합니다. 사용자 검토 기록의 승인은 실험 실행·축 전환·원문 사실의 진실성을 승인하는 권한이 아닙니다.

위키 내 policy_reviews 폴더와 README에서 검토 문서를 확인할 수 있습니다. 읽기 쉬운 전후 비교 문서도 출력합니다.

## 분야를 넘는 대체 탐색과 원문 실패

현재 문제에 직접 관련된 query 외에 공통 메커니즘·다른 분야의 비유 query를 준비할 수 있습니다. 각 query에는 이유와 전이 조건이 있어야 하고 최대 3개만 선택합니다. 입력자가 검색어를 제공하는 계약이며 LLM이 새 검색어를 자율 생성했다고 주장하지 않습니다.

```powershell
.\.venv\Scripts\python -m research_knowledge --data data/case alternatives-prepare RG-ID --queries queries.json
.\.venv\Scripts\python -m research_knowledge --data data/case alternatives-approve ASP-ID --note "사용자: 명시된 query와 범위 승인"
.\.venv\Scripts\python -m research_knowledge --data data/case alternatives-run ASP-ID
```

승인된 정확한 query들로 Crossref 메타데이터만 검색합니다. 자동 재시도·전편 읽기·실험안 변경은 하지 않습니다. 유료 선별/분석이 필요하면 동일 operation ID의 예산과 별도 처리 허가를 사용합니다. 새 탐색 범위는 승인 대기로 둡니다. 원문 확보에 실패하면 승인된 대체 탐색을 준비/실행하거나, 유용한 대체 자료도 없을 때 사용자 입력·보류로 남깁니다. 초록/메타데이터만으로 읽은 논문이나 확정 아이디어를 만들지 않습니다.

## 검증

[검토 시작점](../output/research-policy-20261101/report.ko.md)에서 단순 정리 자동 반영, 조건 변경 보류, 실험안 비교 문서, 승인 대기·중복 억제·자료 없음 처리와 예산 검사를 볼 수 있습니다. 시연의 대체 검색 응답과 지출 예약은 모의 자료이고 실제 API 비용이 아닙니다. 실제 과거 문헌 기록의 원본 DB는 그대로 보존합니다.
