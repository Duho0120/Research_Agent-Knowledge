# 질문 중심 논문 활용: 2~4단계

1단계 experiment_questions의 특정 질문을 출발점으로 사용합니다. 기존 에이전트와 별도 저장소에서 동작하며 실행 기능을 추가하지 않았습니다.

## 2. 지식 충분성 검토

need-prepare는 최신 실험 스냅샷을 검사한 뒤 프로젝트 범위의 기존 FTS5/BM25 메모리와 등록 논문을 검색합니다. 검색어와 필요한 항목(required_aspects)은 현재 질문별로 명시합니다. 범용 의미 검색이나 자유 로그의 지식 부족 자동 발견은 구현하지 않았습니다.

지식 질문만 이 경로를 이용합니다. 상태 정보가 빠진 질문은 needs_context, 직접 비교가 필요한 질문은 local_comparison_required로 돌려주며 논문 읽기를 시작하지 않습니다.

need-assess는 항목별 supported/partial/missing/conflicting, 인용, 이유와 남은 조건을 받습니다. 모든 항목이 supported이고 남은 조건이 없을 때만 sufficient_for_idea_review가 됩니다. 자료가 있지만 부족하면 needs_targeted_reading, 관련 자료가 없으면 no_relevant_registered_knowledge입니다. 이는 전체 논문 이해나 실험 효과 입증 상태가 아닙니다.

로컬 평가는 명시적으로 입력된 판단입니다. 선택적 need-consult는 고비용 모델이 이 판단을 생성하는 경로이며 별도 승인과 정확한 입력 묶음에 결합합니다. 인용 존재 검사는 의미적 지지/충분성의 증명이 아닙니다. 메타데이터와 가능한 활용처는 인용 근거로 허용하지 않습니다. 모델의 의미 판단 품질은 별도 실검증 대상입니다.

관련 지식이 없으면 억지 아이디어를 만들지 않습니다. need-search-request는 사용자 피드백용 pending 검색 요청만 기록합니다. 기존 앱 UI 알림과는 연결하지 않았고, 실제 검색은 실행하지 않습니다.

## 3. 필요한 부분 읽기와 아이디어·기존 축 검토

need-read는 현재 검색된 논문 하나와 아직 해결하지 못한 항목만 선택합니다. 등록 메모 없이 기존 메모리의 원문만 검색된 경우에는 paper:P-...를 선택할 수도 있습니다. 여러 후보를 모두 읽거나 순위대로 대기열을 만들지 않습니다. 후보에 원문이 없으면 먼저 별도 사용자 권한으로 원문을 확보해야 합니다.

need-read-scope는 저장 원문의 명시한 evidence ID로 기존 insight_bundle을 준비합니다. 표·그림은 visual_evidence를 명시하여 기존 승인/분석 경로로 전달할 수 있습니다. 선택 범위 준비는 실제 읽기 완료가 아닙니다. 이번 새 시연은 텍스트만 사용했습니다. OCR/비전 정확성을 새로 검증하지 않았습니다.

고비용 논문 읽기가 필요하면 반환된 bundle_id를 기존 insight-request → insight-extract → insight-review 경로에 전달합니다. 각 실제 호출은 기존 승인과 토큰·시간·비용 추적을 따릅니다. 이 자동 실행을 준비 명령에 숨기지 않았습니다.

need-read-record는 실제 확인한 내용·정확한 인용·미확인 질문을 명시적으로 받아 focused_read 메모와 reading_receipt를 저장합니다. 읽기 기록의 출처는 caller_reported로 표시되며 사람 검증이나 모델 호출을 허위로 만들지 않습니다. 근거 갱신 후에는 receipt를 포함해 need-prepare를 새로 실행하고 충분성을 다시 판단해야 합니다. 원래 부족 판정은 이력으로 남습니다.

need-transfer-prepare는 현재 목표·제약·기존 축, 원문 근거, 이전 판단·결과를 묶습니다. 선택적으로 같은 실험·회차·질문의 비판 검토 완료 research_insight를 연결할 수 있습니다. 충분성 판단 입력에도 이전 보류·실패·관찰을 historical_context로 전달하되 원문 사실과 구분합니다.

need-transfer-review는 propose/hold/reject/no_transfer와 retain/refine/switch/audit를 기록합니다. 기존 방식 유지·단순 대안·아무것도 바꾸지 않기를 비교하고 적용 조건·과제 차이·비교·성공/중단/복귀 조건을 명시합니다. 부족한 지식이나 조건이 남으면 propose를 거절합니다. 관찰 없는 가정만으로도 실행 제안을 만들지 않습니다. 정확히 같은 변경을 다시 제안하면 재시도 이유를 요구합니다. 의미적으로 유사한 반복은 규칙만으로 검출하지 못하며 모델/입력자 검토 대상입니다.

switch도 제안일 뿐 원래 개선축을 바꾸지 않습니다. 실행/사람 출처 승인/학습 권한을 부여하지 않습니다. 기존 실행 어댑터와 연결하지 않았습니다.

## 4. 저장·다음 회차 활용

SQLite가 원본 저장소입니다. experiment_learning에 채택/보류/거절 이유와 근거를 저장하고 프로젝트 RAG에 자동 바인딩합니다. need-result는 외부에서 전달받은 결과 또는 not_run을 추가합니다. 실험을 실행하거나 전달 결과를 독립 검증하지 않습니다. 결과 조건·출처를 보존하며 개선의 보편적 증명으로 해석하지 않습니다.

다음 회차의 새 스냅샷으로 질문과 need-prepare를 만들면, 이전 판단과 조건·결과 및 연결된 원문이 재검색됩니다. 해석/보류 이유는 역사적 참고로 유지하고 원문 근거와 분리합니다. 이번 조건에서 충분성/전이 가능성을 다시 판단합니다. 과거 충분 판정을 새 회차에 그대로 승인으로 복사하지 않습니다.

지식/원문/스냅샷이 바뀌면 진행 중인 검토는 갱신해야 합니다. 오래된 해석은 needs_recheck로 가리고 재확인 경고를 남깁니다. 결과가 추가되면 다음 회차 문맥의 revision도 바뀝니다.

Obsidian은 export 명령으로 생성한 Markdown 보기입니다. experiment_questions/, needs/, targeted_readings/, learning/, literature/, rounds/에서 관계를 확인합니다. 별도 LLM Wiki 앱이나 양방향 동기화는 구현하지 않았습니다. user_notes는 덮어쓰지 않습니다.

## 유료 호출 경로

need-consult-request need_packet NP-... --snapshot snapshot.json --model MODEL
need-consult-request transfer_packet TP-... --snapshot snapshot.json --model MODEL

기본 origin은 agent여서 pending으로 남습니다. 사용자 승인 뒤 need-consult로 해당 묶음만 전송할 수 있습니다. 요청당 1회·이미지 0장, 재시도 없음. 실패 출력은 격리하고 사용량/추정 비용은 기존 telemetry에 기록합니다. 전송 원문과 실험 맥락이 바뀌면 새 범위가 필요합니다. 이번 구현 검증에서는 실제 유료 호출이 없었습니다.

## 검증 자료

scripts/demo_need_workflow.py는 기존 공개 논문 DB를 읽기 전용으로 복사한 새 저장소에서 실행됩니다. 실제 ALCE 텍스트와 작성된 가상 RAG 실험/판단 입력을 사용합니다. 기존 실패 유료 출력은 사용하지 않습니다. 4편 등록 → ALCE 1편의 PDF 4·10페이지 선택 → 판단 기록 → 다음 회차 원문 근거 재사용 → 제안 보류 이유 재검색을 시연합니다.

실험 점수·실제 모델 품질·비용 절감 효과는 측정하지 않았습니다. 가짜 제공자 테스트는 승인·계약·실패·계측 검증이며 실제 고비용 모델 검증이 아닙니다.


## 2026-10-31 실제 모델 검증 후의 분기 보완

실제 gpt-5.5 응답에서는 방법·한계 항목이 모두 supported인데 현재 설정과 미측정 효과를 unresolved_conditions로 함께 반환했습니다. 이전 코드는 이를 모두 추가 논문 읽기로 처리했습니다. 유료 결과와 당시 코드는 보존하고 분기만 로컬에서 수정했습니다.

새 condition_reviews는 각 미해결 조건을 paper_evidence / state_confirmation / empirical_test / execution_permission으로 구분하고, 아이디어 검토를 막는 필수 조건인지를 표시합니다. 논문 근거 부족만 추가 읽기로 보냅니다. 현재 설정은 needs_context, 먼저 해야 할 비교는 needs_local_comparison으로 구분합니다. 실험 효과가 미측정이어도 아이디어 논의를 자동 차단하지 않습니다.

기존 문자열 조건만 있는 결과는 자동으로 ‘논문 부족’으로 간주하지 않습니다. 원문 근거가 충분하면 needs_condition_classification으로 두어 조건 분류를 먼저 요청합니다. 실험 기록끼리 충돌한 인용도 needs_context로 보냅니다. 과거 유료 결과의 상태나 인용은 수정하지 않습니다.

이번 보완은 로컬 테스트와 기존 응답의 로컬 재생으로 확인했습니다. 보완된 계약으로 실제 모델을 다시 호출하지는 않았습니다. 4개 검증에서 첫 사례가 기대 불일치여서 조건부 전이 호출은 실행하지 않았습니다.


## 항목별 평가 범위

재검증에서는 조건 분류가 올바르게 생성됐지만 ‘논문 한계 설명’과 ‘현재 과제에서 측정된 실패율’을 함께 판단해 partial이 나오는 현상이 남았습니다. 새 need-prepare의 --aspect-scopes JSON은 required_aspects의 각 항목에 paper_content / experiment_applicability / empirical_effect / current_state를 지정합니다. 지정한 범위를 모델이 assessment_scope로 그대로 반환해야 합니다. 현재 상태 근거가 없으면 상태 확인, 실제 효과가 미측정이면 직접 비교로 보내고 논문 내용 부족과 분리합니다. 기존 입력은 unspecified로 유지합니다.

이 명시 계약은 로컬 테스트만 통과한 상태입니다. 이전 4회 재검증의 원문 응답을 수정하거나 성공으로 승격하지 않았으며 새 계약으로 추가 유료 호출을 하지 않았습니다. 결과: output/need-model-recheck-20261031/report.ko.md.
