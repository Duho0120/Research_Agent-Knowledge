# 1단계: 실험 상황에서 질문 초안 정리

실험별 목표·판단 기준·현재 개선축·관찰/가정·미확인 사항을 명시적으로 받아 검토용 질문 초안을 저장합니다. 도메인별 질문 목록이나 Bike 전용 분기 없이 입력된 판단 대상과 불확실성을 사용합니다. 질문 수는 공급된 불확실성 수이며 고정 개수나 우선순위가 없습니다.

## 현재 구현 범위

구조화된 입력을 규칙으로 정리합니다. 자유로운 로그를 LLM이 이해하여 문제나 지식 부족을 자동 발견하는 기능은 구현·검증하지 않았습니다. 호출 측이 gaps의 kind, unknown, decision, why_now를 제공해야 합니다. 잘못 분류된 지식/비교/상태 문제를 의미적으로 교정하지 않으며 사용자 검토가 필요합니다. source_ref는 입력 출처 표시이지 실제 파일 존재·주장 사실성 검증이 아닙니다. reported도 독립 검증된 사실로 승격하지 않습니다.

- knowledge: 방법·메커니즘·적용 조건·실패 조건을 확인할 질문 후보. 논문이 반드시 답을 준다고 전제하지 않습니다.
- empirical: 현재 데이터에서 비교·측정해야 할 질문. 논문 설명만으로 실험 효과를 확정하지 않습니다.
- state: 데이터 버전·설정 등 현재 기록을 먼저 확인할 질문.
- required_context가 있으면 needs_context로 표시합니다. 비어 있어도 정보 충분성을 자동 인증하지 않습니다.
- 가정에 근거하거나 관찰이 없으면 조건부 질문입니다. 근거 없이 관찰된 문제라고 만들지 않습니다.
- gaps가 비어 있으면 질문을 강제 생성하지 않습니다. 실험에 문제가 없다는 판정도 아닙니다.

현재 개선축은 보존하고 axis_action은 undecided로 둡니다. 변경의 필요성은 후속 검토 대상입니다. 질문 생성은 외부 검색·RAG·추가 읽기·실험 계획·실행을 호출하지 않습니다. provider 호출 0이며 비용 절감 효과를 측정한 것은 아닙니다.

## 입력

예: examples/questioning/vision.json. 스냅샷 필수 항목:

- project_id, experiment_id, round_id: 프로젝트·실험·회차 식별자
- objective, success_criterion, current_axis: 목표·판단 기준·기존 개선축
- provenance, constraints: 입력 출처와 제약
- observations: id, statement, source_ref, status(reported/hypothesis)
- gaps: id, kind(knowledge/empirical/state), unknown, decision, why_now, observation_ids, alternatives, required_context

빈 observations/gaps/constraints도 명시해야 합니다. 누락 정보를 임의로 채우지 않습니다. 관찰 참조는 스냅샷 안에 존재해야 합니다. 대안이 비어 있으면 특정 해법을 만들어 넣지 않습니다.

## 사용

```powershell
research-knowledge --data data/questioning-demo experiment-questions --snapshot examples/questioning/vision.json --output output/vision-questions.md
research-knowledge --data data/questioning-demo list experiment_questions
```

원본 스냅샷과 SHA-256을 함께 저장합니다. check_questions(store, id, current_snapshot)는 회차·목표·제약·관찰 등이 달라지면 재사용을 거절합니다. 외부 파일은 직접 추적하지 않으므로 호출 측이 최신 스냅샷을 전달해야 합니다. 이 검사는 아직 자동 다음 단계 실행에 연결하지 않았습니다.

## 검토할 사항

질문이 이번 결정과 연결되는지, 관찰과 원인 추측을 혼동하지 않는지, 논문이 필요한 질문인지, 먼저 확인할 정보가 빠지지 않았는지 확인합니다. 추후 실제 LLM 기반 자동 감지를 추가할 때도 이 구조와 출처 구분을 출력 계약으로 사용할 수 있지만 해당 구현은 별도입니다.
