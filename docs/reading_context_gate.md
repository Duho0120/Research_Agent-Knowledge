# 전체 맥락 확인과 실험 적용 관문

논문을 발견한 사실, 본문을 전송한 사실, 의미적 이해, 실험 효과를 서로 구분한다. 실제로 사용할 논문에는 전체 맥락 지도를 만들고 현재 질문의 기법·가정·반례를 심화 독해한 뒤 논문 기반 계획 후보를 작성한다. 모델의 맥락 지도와 정확한 인용은 완전한 이해나 논문의 진실성을 입증하지 않는다.

## 1. 전체 맥락 지도

`reading_context.prepare_context()`는 현재 원문의 모든 추출 text 블록을 SHA와 함께 고정한다. assembled passage를 다시 전송해 원문을 중복시키지 않으며 원문 문장을 잘라 예산에 맞추지 않는다. native/OCR 블록, 전달 페이지, OCR 누락 페이지, 원본 그림·수식 후보 자산의 해시를 추적한다.

`run_reading(kind='reading_context_packet')`는 문제·방법·결과·성립 가정·한계·그림/표의 여섯 관점과 전체 논리를 원문 인용에 연결한다. 핵심 관점이나 OCR가 빠진 상태에서 충분하다고 선언하면 출력이 격리된다. 부족하다는 정상 판단은 부족한 채로 보존한다. 본문 전달 범위와 모델의 판단은 별도 기록이다.

## 2. 질문별 심화 독해

`prepare_deep()`는 맥락 지도와 현재 질문의 insight_bundle을 연결한다. 작동 원리, 조건, 현재 과제와의 차이, 반박 근거, 변경 후보, 비교와 기각 기준을 기록한다. 필수 그림은 최대 4개의 실제 저장 자산으로 지정하고 API에 명시적으로 첨부한다. 맥락 지도에서 그림 확인이 필요하다고 했는데 심화 독해가 이를 생략하면 적용 관문을 통과하지 못한다. 그림 해석은 원문 문장 인용을 대신하지 않는다.

동일 논문·프로젝트에서 출처가 그대로면 맥락 지도를 다음 회차에 재사용할 수 있다. 실제로 질문이 바뀌면 현재 질문의 새 심화 독해와 승인이 필요하다. 예전 질문의 적용 결론을 그대로 가져올 수 없다. 같은 맥락 지도를 이용하는 심화 독해 준비 경로는 같은 질문의 operation ID 변경을 거절한다. 새로운 맥락 지도를 준비하는 저수준 사용자 도구에서도 동일 조사 건에는 기존 operation ID를 유지해야 한다.

## 3. 실험 계획과 비판 검토

`application_gate()`는 ready_for_plan_review / needs_reading / no_transfer / conflicting을 반환한다. ready도 계획 검토 가능 상태이며 실행 허가는 아니다. `experiment_plans.prepare_packet(..., reading_context_id=..., deep_reading_id=...)`에 이를 고정한다.

논문을 method_source로 삼거나 paper/mixed 동기의 propose를 만드는 현재 계획 경로는 ready_for_plan_review를 요구한다. 없으면 모델은 hold로 보류해야 한다. 기존 관찰에서 나온 대안은 논문 기법 채택과 구분한다. 전체 맥락의 원문 인용들도 계획 작성·별도 비판 검토에 제공해 일부 구절만 보고 검토하지 않도록 한다. 관련 없는 모든 논문 주장을 검증하는 것은 아니다.

과거 기록은 보존한다. 새 기준에 맞지 않는 과거 논문 기법 제안은 현재 검증에서 재검토 대상이 될 수 있다. 기존 저수준 라이브러리·사용자 작성 가설·역사적 실험 실행 도구가 모두 이 관문으로 재작성된 것은 아니다. 현재 신규 논문 계획 경로와 사용자 CLI가 통합 경계이며 기존 에이전트 연결은 아직 없다.

## 4. 위키와 다음 회차

paper_context/deep_reading은 source-linked model reading이라는 유형으로 RAG에 들어간다. 논문의 검증된 사실이나 실험 결과로 승격하지 않는다. LLM 위키에 넣을 때도 파생 해석으로 취급하며 실제 원문 진술은 별도 evidence를 인용해야 한다. 새 주제와 중요한 주장 변경은 사용자 검토 대기로 남긴다. 제목·링크 정리 같은 기존 자동 처리 정책은 유지한다.

다음 회차는 맥락 지도·심화 독해·계획·검토·실험 결과/미실행 기록을 질문별로 찾는다. 검색 자체는 새 LLM 호출이나 실험 권한을 만들지 않는다. 원문 텍스트·그림·패킷·모델 출력이 바뀌면 관련 기록과 활성 위키를 재검토 대상으로 취급하고 RAG에서 제외한다. Obsidian은 내보낸 정적 뷰이므로 원문 변경 뒤에는 다시 export해야 표시가 갱신된다.

## 비용·권한

모든 신규 독해 단계는 PolicyProvider와 동일 질문의 PaperBudget operation ID를 요구한다. 기본 건당 700원·KST 일 5,000원을 유지한다. quote_call은 API나 비용 예약 없이 입력 크기·최대 예약액·잔액·차단 이유를 보여준다. 원문을 줄이거나 예산을 올려 자동 실행하지 않는다. 실패한 출력은 보존하되 지식으로 등록하지 않으며 자동 재시도도 하지 않는다.

기본 에이전트 발의 요청은 승인 대기다. 신뢰된 사용자 CLI의 명시적 승인만 해당 범위의 외부 처리를 허용한다. 새 비공개 정보나 예산 예외는 별도 판단 대상이다.

## CLI

전역 `--data`, `--operation`은 하위 명령 앞에 둔다.

```powershell
research-knowledge --data <store> --operation <project:question> reading-context-prepare <paper_id> --context <context.json>
research-knowledge --data <store> --operation <same-id> reading-quote <packet_id> --kind reading_context_packet --local-app-data <app-folder>
research-knowledge --data <store> reading-request <packet_id> --kind reading_context_packet
# 사용자 승인 후에만:
research-knowledge --data <store> --operation <same-id> reading-run <packet_id> --kind reading_context_packet --request <request_id> --local-app-data <app-folder>
research-knowledge --data <store> --operation <same-id> reading-deep-prepare <context_id> <bundle_id> --goal "현재 질문의 방법·가정·반례 확인"
research-knowledge --data <store> reading-gate <bundle_id> --reading-context <context_id> --deep-reading <deep_id>
research-knowledge --data <store> discussion-prepare <bundle_id> --observations <observations.json> --options <options.json> --reading-context <context_id> --deep-reading <deep_id>
```

## 검증을 읽는 방법

실제 공개 원문 준비/비용 견적과 합성 모델을 사용한 구조 검증을 구분한다. 이번 실제 원문의 고비용 전체 맥락 분석은 한도에 걸려 호출하지 않았다. 따라서 합성 시연이 실제 모델의 독해 품질을 입증하지 않는다. 실제 OCR 엔진의 추출 경로는 별도 테스트하며, 이미지 첨부와 누락 차단 테스트가 실제 Vision의 의미 판단을 입증하지는 않는다.

단계별 산출물과 사용자 결정 사항은 `output/comprehension-flow-20261101/README.ko.md`에서 확인한다.
