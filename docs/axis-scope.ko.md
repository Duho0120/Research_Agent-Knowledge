# 현재 개선축을 보존하는 논문 탐색과 수정 범위

## 명시적 입력

`axis_scope.register(store, spec=..., parent_scope_id=None, transition_id=None)`로 프로젝트·실험 ID, 실험/기준 버전, 출처, 현재 축(id/label/rationale), 파이프라인 요소(id/description/value), 변경 가능 요소 목록과 고정 목록을 기록한다. 두 목록은 모든 요소를 중복 없이 덮어야 한다. 입력은 호출자의 스냅샷이며 현재 실행 중인 원래 에이전트 상태를 자동 발견하지 않는다.

`support_current_axis`는 명시된 요소에 관한 검색·적용을 위한 모드다. `review_current_axis`는 현재 축을 재검토하는 조사 모드이며 모든 요소가 고정되고 적용 실험으로 넘어갈 수 없다. 다른 분야 논문에서 같은 수정 대상에 맞는 메커니즘을 찾는 것은 허용한다.

## 연결 흐름

새 `search_workflow.prepare` assessment에는 axis_scope_id가 필요하다. 검색어는 수정 대상 ID를 포함하고, 스키마와 로컬 검증에서 범위를 확인한다. 선별 결과는 현재 축 지원, 별도 전환 후보, 무관/불명확을 구분한다. 지원 모드에서 다른 축 후보는 register_only로 남긴다. 기준/축이 바뀐 패킷은 유료 호출이나 외부 조회 전에 다시 준비해야 한다.

질문 생성 snapshot에 axis_scope_id를 제공하면 문자열 current_axis와 일치하는지 확인하고 질문 문장에도 현재 축을 포함한다. scope ID가 없는 과거 질문은 기존 출처가 보존된 논의 자료이며 축 연결이 검증됐다는 뜻이 아니다.

`experiment_plans.prepare_packet`은 axis_scope_id와 change_spec을 받아 계획 범위를 묶는다. 독해 context에 축 ID가 있으면 계승하며 다른 ID로 바꿔 붙일 수 없다. CLI discussion-prepare에서 --axis-scope / --change-spec / --readiness / --proposed-stage를 제공한다.

새 `exploration.create_family`는 준비 상태뿐 아니라 현재 axis_scope_id도 요구한다. `propose_attempt`에는 change_spec={target_element, proposed_state, reason}를 제공한다. proposed_state는 모든 요소를 포함해야 하며, 지정된 대상 하나만 기준값과 달라야 한다. 각 후속 시도도 같은 기준 상태와 비교한다. 이전 기록을 덮어쓰거나 완료한 시도 횟수를 초기화하지 않는다.

## 별도 전환 제안

`propose_transition`에는 새 축, 새 변경/고정 요소, 이유, 원문/실험/준비 상태 근거, 기대 효과, 위험, 비교 설계를 제공한다. pending_user_review가 되며 현재 축을 바꾸지 않는다. `review_transition`은 실제 사용자의 구체적 approve/hold/reject 결정을 기록하는 경로다. 모델 제안이나 모델 keep을 승인으로 바꾸면 안 된다.

승인만으로도 활성 축은 유지한다. 승인한 내용과 일치하는 새 스냅샷을 register로 명시적으로 등록해야 로컬 head가 바뀐다. 이 단계에서도 기준값·실험 버전을 몰래 바꾸거나 오래된 근거를 사용할 수 없다. 외부 API나 실제 실험의 실행 허가는 별도다. 기존 연구 에이전트를 수정하는 기능은 없다.

## 지식화와 한계

축 스냅샷·전환 제안은 프로젝트별 caution 검색 카드와 axis_scopes/axis_transitions 위키 문서에 보존한다. 현재/과거 상태를 구분하고 과거 기록을 유지한다.

검사 대상은 선언된 구조화 상태다. 실제 임의 코드의 변경이나 런타임 차이를 자동 입증하지 않는다. 요소의 세분화와 아이디어의 의미적 축 일치는 검토가 필요하다. 구성 모델의 여러 파라미터를 하나의 요소로 담았다면 단일 파라미터 변경 검사를 한 것이 아니다. 기존 요소 목록에 없는 요소를 몰래 추가할 수 없으며, 그런 설계 변경은 새로 검토해야 한다.

CLI: axis-scope-prepare --spec JSON [--parent ID] [--transition ID], axis-scope-show ID, axis-transition-propose SCOPE --spec JSON, axis-transition-review ID --decision approve|hold|reject --note TEXT. 검증 작업은 실제 기록 재생과 오프라인 계약 검사를 사용했고 유료 LLM 검색 품질을 새로 평가하지 않았다.
