# 논문 적용 전제와 구성 모델 품질 점검

`application_readiness.create()`는 프로젝트, 실험 조건, 명시적 실험 유형과 원문/로컬 조건 대응표를 받는다. `single_change`에는 구성 모델 결합 규칙을 적용하지 않는다. `component_combination`에는 동일 데이터·평가·특징·목표값의 단독 검증 지표와 호출자가 사전 지정한 허용 악화 폭을 요구한다.

조건 상태는 matched/adapted/unknown/unmet이다. matched/adapted는 정확한 원문 인용과 로컬 JSON 파일·JSON pointer·기대값을 연결한다. 경로·파일 해시·값은 검증하지만 자연어 조건의 의미를 자동 입증하지 않는다. 다른 목표/평가 분할의 숫자를 같은 성능으로 비교하지 않는다. 학습 적합 오차 또는 확인용 점수로 구성 모델 검증 준비를 대신할 수 없다.

준비 상태는 ready_for_application 또는 needs_preflight_diagnostics다. 후자는 `gate(stage="diagnostic")`를 허용하고 `stage="application"`을 막는다. 이 gate는 새 실행/외부 API 허가가 아니다. 품질이 약한 구성 모델도 다양성으로 도움이 될 가능성은 있으므로 허용 폭은 범용 법칙이 아니라 현재 질문의 정책이며, 별도 진단 가설을 막지 않는다.

새 `exploration.create_family()`에는 readiness_id, experiment_mode, exploration_stage를 명시한다. 기존 탐색 기록은 보존하고 준비 상태 없이 새 시도를 계속하는 것은 막는다. 이미 종료한 묶음을 이름만 바꿔 다시 시작하는 근거로 이 기록을 사용하지 않는다.

`experiment_plans.prepare_packet()`에 readiness_id/proposed_stage를 주면 준비 상태의 해시를 계획 패킷에 묶는다. 전제가 바뀌면 새 입력 범위가 필요하며, application 준비가 안 됐다면 유료 계획 호출 전에 막는다. readiness_id 없는 기존 discussion 계획은 과거 논의 자료이며 실행 준비를 뜻하지 않는다.

결합 적용 결과를 `exploration.record_result()`에 넣을 때 combination_measurements={"baseline_id": "...", "component_metrics": {"baseline": ..., "component": ...}}를 함께 제공한다. 혼합 점수·방향·최소 개선 폭은 고정된 정책을 사용한다. 기존 기준선만 이기면 baseline_gain_only_no_combination_advantage, 최고 단독 모델도 이기면 combination_gain_candidate로 구분한다. 어느 경우도 재현·인과 효과의 확정이나 운영 모델 교체가 아니다.

준비 상태는 프로젝트별 caution 검색 카드와 Obsidian 호환 application_readiness 문서로 보존한다. 원문이나 로컬 측정 파일이 사라지거나 바뀌면 과거 준비 상태를 재사용하지 않는다. 중요한 실험안 변경과 실제 실행은 기존 검토/권한 경계를 유지한다.

CLI: readiness-prepare --spec <json>, readiness-show <id>. 새 탐색 입력 JSON에는 experiment_mode, readiness_id, exploration_stage를 포함한다. 이 기능 자체는 외부 호출이나 학습을 실행하지 않는다.

실제 Bike 진단은 별도 task-owned 산출물에 있다. 내부 검증에서는 새 GBR 후보가 더 경쟁력 있었지만 새 혼합·원래 개발·확인용·Kaggle 개선은 측정하지 않았다. 이번 구현에서 새 고비용 LLM 의미 판단 검증은 수행하지 않았다.
