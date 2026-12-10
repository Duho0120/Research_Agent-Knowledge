# 논문 기능의 실험 조건 대조

과거 실험 관찰의 conditions와 현재 작업이 명시한 execution_conditions를 비교한다. 필요한 조건 이름(required_conditions)은 작업별로 입력한다. 모든 공급된 키도 함께 비교하므로 선택한 일치 항목만 보여 차이를 숨기지 않는다. Bike/영상/예측 지표·모델·런타임 이름을 강제하지 않는다.

같음/다름/누락을 타입 보존 해시로 판정한다. True와 1을 같은 조건으로 취급하지 않는다. None/미제공은 unknown이다. 조건이 다르거나 빠지면 needs_condition_review, 전부 같으면 same_declared_conditions다. 일치는 선언된 과거 점수의 비교 가능성일 뿐 미래 개선이나 과학적 타당성·실행 허가가 아니다.

context_review.prepare는 동일 프로젝트에 속하거나 명시적으로 바인딩된 실험 기록만 받는다. 원본 기록 해시와 현재 조건을 봉인한다. 원본이나 조건이 바뀌면 새 검토가 필요하다. 중요한 조건을 입력하지 않으면 자동 발견하지 못하며, 자연어로 다른 이름을 쓴 조건의 의미적 동등성도 입증하지 않는다.

experiment_plans.prepare_packet의 context_review_id를 주면 bundle.context.execution_conditions와 일치를 검사하고 검토 해시를 고정한다. 계획 생성/비판 payload에 비교 기록을 전달한다. 다르다는 이유로 논문이나 진단 실험 자체를 차단하지 않고, 과거 개선 수치를 현재 효과처럼 가져오지 않도록 지시한다. 의미 판단은 모델 검토가 필요하며 스키마 검사가 의미적 과장을 모두 잡는 것은 아니다. 옵션이 없는 기존 논의안은 조건 대조 완료로 취급하지 않는다.

기록은 프로젝트별 caution 검색 카드와 Obsidian 호환 context_reviews 폴더로 내보낸다. CLI context-review-prepare --spec / context-review-show, discussion-prepare --context-review를 지원한다. 기존 에이전트와 연결하거나 모델 학습·외부 API를 실행하지 않는다.
