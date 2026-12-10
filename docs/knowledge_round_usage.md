# 지식화와 회차 간 활용

[실제 Bike 기록으로 확인한 한국어 설명과 예시](../output/bike-round-memory-20261027/report.ko.md)를 확인하세요.

구현은 `src/research_knowledge/round_memory.py`, 계획 연결은 `planning.py`, CLI와 Obsidian은 각각 `cli.py`, `wiki.py`에 있습니다. SQLite 원장에서 명시적으로 프로젝트에 연결한 분석·관찰·보류 사유만 검색합니다. 외부 모델 호출이나 원래 에이전트 연결은 하지 않습니다.

CLI: `memory-bind`, `memory-search`, `round-context`, `round-context-check`, `plan --round-context`. 현재 검색은 FTS5/BM25와 제한된 한영 용어 연결이며 임베딩 의미 검색은 아닙니다. 다음 계획의 입력 자료와 근거 연결까지 구현했으며 원래 실행 루프에서 LLM이 이를 자동 소비하는 연결은 후속 작업입니다.

테스트 근거: `output/round-memory-final-tests.xml`. 실제 예시: `scripts/demo_bike_round_memory.py`. 최신 사용량 기록과 새 API 호출 유무는 실행 보고서에서 별도 구분합니다.


최신 실제 환류 검증: [비판 검토·5분할 비교·다음 회차 검색](../output/bike-critique-recheck-20261027/report.ko.md). 추가 명시 승인 후 비판 검토가 통과해 실제 비교를 완료했고, 새 감사 관찰을 검색에 반영했습니다. 기존 설명의 ‘유료 검토 승인 대기/실제 비교 미실행’은 그 설명 작성 당시의 상태입니다. 원래 연구 에이전트 연결과 자동 다음 계획 생성은 계속 미연결입니다.
