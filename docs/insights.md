# 실험 질문별 논문 인사이트

목적은 현재 실험의 개선 아이디어를 얻는 것입니다. 전체 논문을 모두 분석하거나 모든 주장을 감사하는 것이 완료 조건은 아닙니다. 새 공통 경로는 `insights.py`이며 기존 전체 분석·비판 검토·Bike 고정 실행 경로는 선택적으로 보존합니다.

## 공통 흐름

1. 프로젝트/회차, 질문, 목적, 관측된 문제, 제약, 기준 실험·기존 시도·사용자 인사이트 상태를 입력합니다. 특정 대회 필드나 월별 비교 프로토콜은 필수값이 아닙니다. 알 수 없는 상태를 빈 상태로 바꾸지 않습니다.
2. 이미 보존한 논문에서 관련 본문/방법/조건/표·그림 근거를 선택합니다. 자동 제안은 FTS5 키워드 검색이며 완전성 보장이 아닙니다. 명시 근거 ID로 선택 범위를 바꿀 수 있습니다. 원문은 그대로 보존하고 선택 문장은 잘라 보내지 않습니다.
3. 승인된 호출로 0~3개 아이디어를 제시합니다. 논문의 원문 인용과 주장, 제안한 변경, 기대 이득(미측정), 작동 이유, 적용 조건, 실험과의 차이, 비교 방법, 기각 기준을 분리합니다.
4. 아이디어가 있으면 그 아이디어와 전달된 관련 근거만 별도로 검토합니다. 무관한 논문 주장 전체의 검토를 요구하지 않습니다. 유지·수정·기각·불확실을 기록합니다. `keep`은 토론할 가치가 있다는 뜻이며 실행 승인이 아닙니다.
5. 쓸 아이디어가 없으면 `no_transfer`, 필요한 근거가 없으면 `insufficient_evidence`로 끝납니다. 이때 불필요한 두 번째 모델 호출을 하지 않습니다. 질문·읽은 범위·미확인 내용과 종료 이유도 지식화합니다.
6. 검토한 아이디어/기각 사유/읽기 한계를 SQLite에 보존하고 Obsidian에 표시합니다. FTS5 회차 간 검색으로 다시 참고할 수 있습니다. 원문이 바뀌거나 폐기되면 오래된 근거를 다시 사용하지 않습니다.

## 읽기를 어디까지 하나

아이디어의 근거와 적용 조건을 판단할 만큼 읽으면 멈춥니다. 초록·결론만으로 조건을 알 수 없으면 방법·관련 실험·표·그림으로 범위를 넓힙니다. 새 범위는 새 bundle과 승인 범위에 고정되며 자동으로 전체 논문 읽기로 확대하거나 추가 API 호출하지 않습니다. 현재 선택은 근거 ID 또는 키워드 제안이며 자율 페이지 탐색기는 아닙니다. `pages_supplied`는 선택한 근거가 있는 페이지 번호이고, 해당 페이지 전체를 읽었다는 뜻이 아닙니다.

OCR은 기존 PDF 수집기의 스캔/낮은 텍스트 페이지 처리와 원문 위치 보존을 재사용합니다. 새로 선택한 표·그림 영역은 명시적인 visual evidence ID와 이미지 예산이 있어야 Vision에 전달합니다. 그림이 필요하지 않으면 이미지 호출이 없습니다. 아이디어 비판 검토는 이미지를 재전송하지 않으며 그림에서만 확인 가능한 핵심 내용은 미확인으로 남겨야 합니다. 인용 문자열의 존재 검사는 의미 타당성·OCR 정확도·수치 정확성 보장이 아닙니다.

## 후속 요청

| 종류 | 저장/처리 | 자동 실행 |
|---|---|---|
| state_confirmation | 최신 상태·사용자 정보 확인 대기 | 없음 |
| execution_permission | 별도 실험 허가 요청; 실행 승인이 아님 | 없음 |
| paper_search | agent-origin 외부 논문 탐색 승인 대기 요청 | 없음 |
| source_review | 저장 원문·인용 지원 범위 확인 대기 | 없음 |
| deeper_reading | 필요한 방법·조건·그림을 더 읽기 위한 요청 | 없음 |

원래 앱 피드백 화면/알림과는 아직 연결하지 않습니다. 이전 유료 실행의 출력과 잘못 분류된 과거 요청은 이력으로 보존하며 소급해서 새 모델 출력처럼 고치지 않습니다. 새 스키마부터 명시한 유형을 사용합니다.

## CLI

기존 `attach`/`ingest`로 로컬에 보존한 paper ID를 사용합니다. 새 경로는 `analysis` 기록이나 실행 프로토콜이 없어도 됩니다. `examples/insight_context.json`의 예시를 실제 실험 맥락으로 바꿔 사용하세요.

```powershell
research-knowledge insight-prepare P-... --context examples/insight_context.json --evidence E-methods E-conditions
research-knowledge insight-request IB-... --origin agent --model gpt-5.5
# 위 두 명령은 네트워크를 사용하지 않습니다. agent 요청은 pending입니다.
# 다음 명령은 실제 사용자가 해당 전송/호출 범위를 승인할 때만 수행합니다.
research-knowledge approve R-... --note "사용자가 질문·근거 전송과 추출/검토 최대 2회를 승인"
research-knowledge insight-extract IB-... --request R-... --local-app-data "C:\Users\USER\ResearchAgent" --credential-source environment
# 아이디어가 있는 draft_insights일 때만 선택적으로 1회 검토합니다.
research-knowledge insight-review RI-... --request R-... --local-app-data "C:\Users\USER\ResearchAgent" --credential-source environment
research-knowledge export --vault vault
research-knowledge memory-search "다음 회차의 문제" --project your-project
```

외부 호출은 모델·질문·근거·그림 해시와 요청 범위에 고정되며 자동 재시도하지 않습니다. 토큰·시간·비용은 기존 원장에 `experiment_insight_extraction`, `experiment_insight_review`로 기록합니다. 이 변경은 기능 목적과 읽기 완료 조건 조정이며 토큰 효율화나 비용 절감 효과 측정은 아닙니다.

## 이번 확인 범위

새 경로는 모의 LLM과 임시 데이터로 검증했습니다. 이미지 분류/텍스트 검색/배터리 소재의 맥락에서 전체 분석과 Bike 프로토콜 없이 동작했습니다. 실제 Bike 논문은 읽기 전용 원장으로부터 별도 저장소에 사본을 만들고 4·16페이지의 두 근거를 선택하는 미리보기까지만 수행했습니다. 이것이 충분한 선택인지는 아직 새 LLM으로 판정하지 않았습니다.

일반 실험 코드 생성·실행은 제공하지 않습니다. 아이디어는 참고용으로 다음 회차 검색에 들어가며, 범용 인사이트를 실행 가능한 새 프로토콜로 만드는 연결은 별도 작업입니다. 기존 grounded planner의 고정 프로토콜 실행 기능과 혼동하지 않습니다.

[구현·검증 보고서](../output/insight-workflow-20261029/report.ko.md)

여러 논문을 함께 읽고 아이디어를 종합하는 경로는 [multi_paper.md](multi_paper.md)에 구현 범위와 한계를 정리했습니다.
