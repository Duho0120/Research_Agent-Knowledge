# 연결 전 독립 논문 기능 사용 안내

이 문서는 별도 `Research_Agent-Knowledge` 저장소의 현재 경로입니다. 기존 자율 연구 에이전트·Final_Project·배포 환경을 변경하지 않습니다. UI는 CLI와 Obsidian 호환 Markdown이며 별도 LLM Wiki 앱이나 기존 앱 화면을 만들지는 않았습니다.

## 지금 볼 결과물

[완성본 검토 자료](../output/standalone-knowledge-20261031/final/README.ko.md)부터 확인하세요. 실제 유료 Bike 계획·검토 결과의 사본을 이용합니다. 다음 회차는 시연용 질문이며 원래 에이전트가 실제로 새 회차를 시작했다는 뜻이 아닙니다.

```mermaid
flowchart TD
    A[현재 실험의 목표·관찰·제약과 질문] --> B[프로젝트 지식·등록 논문 검색]
    B --> C{질문에 충분한 근거인가?}
    C -->|부족| D[사용자 승인 후 검색·필요한 부분 읽기]
    C -->|상태 미확인| E[상태 확인 요청]
    C -->|효과 미측정| F[비교 필요 기록]
    D --> B
    C -->|아이디어 검토 가능| G[논문 적용 판단과 관찰 기반 계획 분리]
    G --> H[독립 비판 검토]
    H --> I[유지·수정·보류·기각]
    I --> J[SQLite와 Obsidian에 출처·한계·결과 보존]
    J --> B
```

탐색 결과는 고정 읽기 대기열이 아닙니다. 여러 논문을 등록하고 현재 질문에 필요한 부분만 읽습니다. 서로 다른 역할의 근거가 필요할 때 기존 corpus/synthesis 경로를 사용하며 전부 종합하도록 강제하지 않습니다. 무관하거나 도움 되는 자료가 없을 때도 정상 결과로 남기며 아이디어를 만들어 채우지 않습니다.

## 기능과 검증 수준

| 기능 | 독립판 상태 | 확인 자료와 한계 |
|---|---|---|
| 실험별 질문 | 구조화한 목표·관찰·지식/상태/실측 공백에서 생성 | 자유 로그를 읽어 모든 문제를 자동 발견하는 모델은 아님 |
| 논문 검색 | 승인에 묶인 Crossref 메타데이터 검색·후보 선별 | 자동 원문 확보는 하지 않음. 원문 파일을 별도 첨부해야 함 |
| 논문 등록·선택 읽기 | 읽기 수준·미확인 항목·질문별 필요 구분 | 발견 수가 많아도 자동 순위 읽기나 전편 분석을 하지 않음 |
| PDF/OCR/표/그림 | 원문·페이지/영역·추출 방식·품질 경고 보존, Tesseract와 선택 이미지 입력 | 수식·그래프 수치·읽기 순서의 일반 정확성을 보장하지 않음 |
| 실제 고비용 LLM | 기존 유료 분석·선택 읽기·충분성·전이·계획/독립 검토 사례 존재 | 제한된 사례이며 모든 분야의 모델 품질 인증은 아님 |
| 충분성 분기 | 논문 내용·적용성·실측 효과·현재 상태 구분 | 인용문 존재는 의미적 타당성 증명이 아님 |
| 계획과 비판 검토 | 출처·동기·비교·유지/단순 대안·미변경·미완료 조건 구분 | keep도 토론 후보이며 실행 권한 없음 |
| 지식화 | SQLite 원본 + Obsidian 투영 | 별도 Wiki AI, 사용자 메모 자동 수집·양방향 동기화 없음 |
| 다음 회차 RAG | 프로젝트별 FTS5, 이전 계획·검토·결과와 원문 동반 | 임베딩·범용 의미 검색이 아님. 한국어 전문용어 누락 가능 |
| 결과 환류 | not_run 또는 출처·조건을 갖춘 사용자 보고 결과 | 자동 실험 실행이나 독립 측정으로 둔갑시키지 않음 |
| 비용 추적 | 호출별 토큰·추론/캐시 부분 집계·시간·추정 비용·실패 보존 | API 미보고 사용량은 미집계. 전체 과거 대화 비용이 아님 |
| 기존 에이전트 승인 UI/실행 루프 | 연결하지 않음 | 다음 통합 단계에서 검토할 계약이며 현재 작업 범위 밖 |

OCR의 기존 실제 실행 기록은 [OCR 결과](../output/ocr-real-20261027/results.json)에 있습니다. 한영 깨끗한 합성 한 줄 및 실제 논문 선택 페이지의 제한적 확인입니다. 전체 본문·그림 3장 입력 이력은 [이전 분석 보고서](../output/bike-completion-20261027/report.ko.md), 이후 비판 검토·과거 사본 비교는 [후속 보고서](../output/bike-critique-recheck-20261027/report.ko.md)에 있습니다. 날짜와 상태가 다른 역사적 기록이므로 이번 새 실행으로 합산하지 않습니다.

## 계획 기록이 뜻하는 것

- `experiment_plan`: 논문의 적용 판단과 실험 계획의 동기를 분리한 초안. 모델 생성 결과이며 미측정.
- `experiment_plan_review`: 별도 호출의 비판 검토. 원문·초안·관찰에 결합하며 사람의 승인 아님.
- `experiment_plan_outcome`: 미실행 또는 사용자가 보고한 조건부 결과. 출처·조건과 확인 수준을 보존.

새 계획/검토는 성공할 때 프로젝트에 자동 연결합니다. 기존 저장된 성공 기록에는 discussion-archive를 한 번 사용합니다. 실패 출력과 잘못된 인용은 원본 실패 이력에 남기며 활성 지식 카드로 승격하지 않습니다.

검색은 원문 주장, 해석·계획, 모델 검토, 실험 관찰을 구분합니다. 기존 관찰을 새 실험의 측정으로 취급하지 않습니다. 충분성 입력으로 다시 사용할 때 원문은 `sources`, 이전 판단·보류·미실행은 `historical_context`로 전달합니다. 이전 출력의 문장만 논문 근거로 인용할 수 없습니다.

새 검토가 추가되거나 원문·관찰·계획·검토가 바뀌면 기존 회차 참고 자료는 다시 준비해야 합니다. hold/revise/reject와 충돌하는 검토가 있으면 긍정 후보로 취급하지 않습니다. not_run 기록에는 수치가 있을 수 없습니다.

## 독립 CLI 사용

저장소 루트에서 실행합니다. 아래 ID는 자신의 출력으로 바꾸세요. 모든 `approve`, 사용자 출처 검토와 결과 보고 명령은 신뢰된 로컬 사용자용입니다. 실제 에이전트에 그대로 셸 권한을 주는 인증 시스템이 아닙니다.

```powershell
# 오프라인: 기존 선택 읽기 bundle과 명시적인 관찰·작성자 후보를 묶음
.\.venv\Scripts\python -m research_knowledge --data data/my-case discussion-prepare IB-ID --observations observations.json --options options.json
# options.json은 []도 가능. 후보 설명은 논문 증거나 측정 결과가 아님.

# 에이전트 기원은 항상 pending. 준비·요청만으로 API를 호출하지 않음
.\.venv\Scripts\python -m research_knowledge --data data/my-case discussion-request EPP-ID --kind experiment_plan_packet --model gpt-5.5
# 사용자가 해당 원문·실험 정보의 외부 전송과 호출에 동의한 후 실행
.\.venv\Scripts\python -m research_knowledge --data data/my-case approve R-ID --note "사용자: 해당 입력의 외부 전송과 계획 호출 1회 승인"
.\.venv\Scripts\python -m research_knowledge --data data/my-case discussion-run EPP-ID --request R-ID --local-app-data C:\Users\USER\ResearchAgent --credential-source environment --max-output-tokens 4000 --max-input-bytes 60000

# 독립 검토는 생성과 별도로 frozen packet·요청·호출 1회를 사용
.\.venv\Scripts\python -m research_knowledge --data data/my-case discussion-review-prepare EP-ID
.\.venv\Scripts\python -m research_knowledge --data data/my-case discussion-request EPRP-ID --kind experiment_plan_review_packet --model gpt-5.5
# 해당 검토 입력·호출에 승인한 뒤 approve와 discussion-run 사용

# 아래는 API 없이 조회·내보내기·다음 회차 검색
.\.venv\Scripts\python -m research_knowledge --data data/my-case discussion-show EP-ID
.\.venv\Scripts\python -m research_knowledge --data data/my-case discussion-show EPR-ID --kind experiment_plan_review
.\.venv\Scripts\python -m research_knowledge --data data/my-case memory-search "현재 실험에 필요한 질문" --project PROJECT-ID
.\.venv\Scripts\python -m research_knowledge --data data/my-case round-context --project PROJECT-ID --round NEXT --question "현재 질문" --constraints constraints.json --output next-round.md
.\.venv\Scripts\python -m research_knowledge --data data/my-case round-context-check RC-ID
.\.venv\Scripts\python -m research_knowledge --data data/my-case export --vault vault
.\.venv\Scripts\python -m research_knowledge --data data/my-case usage --format markdown
```

키를 명령행·관찰 JSON·보고서에 넣지 마세요. 기존 명시적 saved/environment 설정을 사용하며 .env를 자동 탐색하지 않습니다. 각 discussion 요청은 1회이며 자동 재시도하지 않습니다. 입력 byte 제한은 호출 전에 검사하며 초과 시 본문을 자르지 않고 차단합니다. 출력 상한은 추론을 포함하며 토큰 수나 달러 총량의 엄밀한 상한은 아닙니다. 여러 번 실행할 때도 승인과 ledger를 별도로 확인해야 합니다. 저장된 실검증 runner는 최대 2회/누적 사용량 중단 조건을 추가 적용했습니다.

결과 환류 JSON 예시:

```json
{
  "status": "not_run",
  "note": "비교 프로토콜과 실행 어댑터가 아직 준비되지 않음",
  "metrics": {},
  "conditions": {},
  "provenance": "신뢰된 사용자의 미실행 보고"
}
```

```powershell
.\.venv\Scripts\python -m research_knowledge --data data/my-case discussion-outcome EP-ID --report outcome.json
```

실제로 완료된 결과를 사용자가 제공할 때만 `user_reported_completed`에 지표 수치와 비교 조건을 입력합니다. 이는 독립 측정으로 표시되지 않습니다. 실패는 `user_reported_failed`로 남길 수 있고 결과는 덮어쓰지 않습니다. 자동으로 축을 바꾸거나 실행을 승인하지 않습니다.

## 재현·검사

```powershell
# 오프라인 실제 결과 재사용. 새로운 출력 폴더를 지정해야 함
.\.venv\Scripts\python -X utf8 scripts/demo_plan_memory.py --output output/my-review-copy
.\.venv\Scripts\python -m pytest -q
```

완성본에서 가장 먼저 고칠 부분을 판단하려면 질문→검색 자료→논문 판단→후보 동기→독립 검토→미실행 기록→다음 회차 근거가 자연스럽게 이어지는지 보세요. 논문을 억지로 적용하는지, 현재 상태를 추측하는지, 미측정 효과를 성과로 쓰는지가 핵심 검토 지점입니다. token 효율화와 임베딩 도입은 이 기능·품질 검토 후 결정합니다.


## 후속 LLM 위키 계층

주제별 지식 통합·변경안 생성·버전·상충 관리·RAG 연결을 추가했습니다. 현재 동작과 실제 모델 검증 구분은 [LLM 위키 안내](llm_wiki.md)를 참고하세요. 기존 기록의 자동 내보내기와 새 주제 지식 문서의 관리 영역을 분리합니다.
