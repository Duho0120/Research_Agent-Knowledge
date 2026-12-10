# LLM 위키: 주제 지식의 통합과 갱신

이 저장소의 LLM 위키는 별도 앱이 아니라 **현재 질문에 필요한 원문·기록을 LLM이 주제 지식으로 통합하고 버전으로 유지하는 계층**입니다. SQLite가 버전·출처·작업의 원본이고 Obsidian은 그 결과를 보는 Markdown 뷰입니다.

## 이번 구현

- wiki_packet: 선택한 1~12개 근거, 기존 페이지 버전, 관련 페이지 최대 6개를 고정합니다. 새 논문 전부 읽기나 라이브러리 전체 전송은 하지 않습니다.
- wiki-generate: 승인된 모델 호출 1회로 변경안을 작성합니다. pending/다른 입력/변경된 출처는 차단합니다. 호출별 토큰·시간·추정 비용을 기존 ledger에 기록하며 자동 재시도하지 않습니다.
- wiki_change: 원문 인용·주장 종류·적용 조건·기존 주장 변경 이유·상충 유지 여부를 검사한 미적용 변경안입니다.
- wiki-apply: 검사된 변경안을 새 버전으로 적용합니다. 같은 페이지가 먼저 바뀌면 실패합니다. 원문·이전 기록·이전 위키 버전을 덮어쓰지 않습니다.
- wiki_head / wiki_revision / wiki_log: 현재 페이지, 변경 전후의 불변 버전, 적용 이력을 구분합니다.
- topic_wiki: 주제별 Markdown, 색인과 적용 이력. topic_wiki_revisions: 이전 버전 보기. 기존 논문별·실험별 내보내기와 사용자 메모를 덮어쓰지 않습니다.
- 프로젝트 RAG: 위키를 **파생 지식**으로 검색하며 원문 주장이나 새 측정 결과로 승격하지 않습니다. 필요 기반 판단은 원문을 sources, 파생 위키와 검토는 historical_context로 받습니다.

## 지식 종류와 검사

| 종류 | 허용 근거 | 확인 수준 |
|---|---|---|
| paper_statement | 선택한 논문 evidence의 정확한 인용 | 인용 위치·유형 확인. 의미적 지지까지 증명한 것은 아님 |
| reported_observation | 완료/실패로 명시한 사용자 보고 결과 | 사용자 보고이며 독립 측정이 아님 |
| interpretation | 원문 또는 유효한 계획·검토·결과 기록 | LLM/입력자의 해석이며 일반 효과·현재 상태의 증거가 아님 |
| open_questions | 별도 미확인 질문 목록 | 사실 주장으로 사용하지 않음 |

미실행 기록과 계획·비판 검토는 측정 관찰로 분류할 수 없습니다. 이전 주장을 수정할 때 claim_changes에 ID와 이유가 필요하며, 제거/대체할 때 retired_claims에 이유가 필요합니다. 이전 상충을 조용히 제거할 수 없고 유지 또는 명시적 해소와 근거를 기록해야 합니다. 해소 이유가 진짜 타당한지는 사람이 검토해야 합니다.

lint는 출처 변경·버전·링크·기록된 미해결 상충을 검사합니다. **새로운 의미적 상충을 스스로 발견하는 별도 LLM 감사는 이번에 구현하지 않았습니다.** 갱신 모델에는 상충 확인을 요구하지만 그 품질은 실제 검증 대상입니다. 또한 서로 다른 이름의 유사 주제를 자동 병합하지 않습니다.

## 실행 절차

```powershell
# sources.json: [{"kind":"evidence","id":"E-ID"}, {"kind":"experiment_plan","id":"EP-ID"}]
.\.venv\Scripts\python -m research_knowledge --data data/my-case wiki-prepare --project PROJECT --topic "현재 질문의 주제" --question "무엇을 반영할 것인가" --sources sources.json
.\.venv\Scripts\python -m research_knowledge --data data/my-case wiki-request WPK-ID --model gpt-5.5
# 위 요청은 pending. 사용자가 해당 입력의 외부 전송·유료 호출을 승인한 뒤에만:
.\.venv\Scripts\python -m research_knowledge --data data/my-case approve R-ID --note "사용자: 해당 위키 입력 외부 전송과 모델 호출 1회 승인"
.\.venv\Scripts\python -m research_knowledge --data data/my-case wiki-generate WPK-ID --request R-ID --local-app-data C:\Users\USER\ResearchAgent --credential-source environment --max-output-tokens 4000 --max-input-bytes 60000
# 반환된 WC-ID의 변경안은 아직 적용되지 않았음. 내용 확인 후:
.\.venv\Scripts\python -m research_knowledge --data data/my-case wiki-apply WC-ID
.\.venv\Scripts\python -m research_knowledge --data data/my-case wiki-show WP-ID
.\.venv\Scripts\python -m research_knowledge --data data/my-case wiki-lint --project PROJECT
.\.venv\Scripts\python -m research_knowledge --data data/my-case export --vault vault
```

직접 작성한 변경안은 wiki-propose WPK-ID --content change.json으로 검사합니다. 이 경로는 caller_reported이며 외부 모델 호출로 표시하지 않습니다. 모델이 작성했다는 출처에는 실제 completed 작업과 해당 frozen packet이 필요합니다. approve 등의 CLI는 신뢰된 사용자용이며 인증된 기존 앱 피드백 UI는 연결하지 않았습니다.

## 실제 로컬 시연과 검증 범위

[이번 시연](../output/llm-wiki-20261031/README.ko.md)은 공개 논문과 저장된 비공개 Bike 계획·미실행 기록의 사본에서 주제 2개를 만들고, 관련 문서를 연결하고, 주장 수정과 이력 보존·다음 회차 검색·출처 변경 차단을 확인합니다. 그 문장은 Codex가 작성해 caller_reported로 남깁니다. 실제 외부 모델 합성으로 주장하지 않습니다.

외부 모델 경로는 모의 provider로 승인·실패 격리·입력 상한·과금 기록을 검사했습니다. 실제 gpt-5.5 변경안 1회용 packet과 요청은 별도로 준비했으며 사용자의 새로운 입력 범위 승인 전까지 pending으로 둡니다. 실제 위키 모델 검증이 수행되면 별도 보고서를 남기고 이번 로컬 시연과 구분합니다.

토큰 효율화는 하지 않았습니다. 매번 모든 위키를 전송하지 않지만, 실제 절감 효과를 입증하지 않았으며 갱신 비용과 이후 사용 비용을 따로 측정해야 합니다. 자동 원문 확보·범용 의미 검색은 여전히 별도 범위입니다. 기존 연구 에이전트·실험·제출·배포에는 연결하지 않습니다.


## 2026-11-01 실제 실패의 원인과 수정

실제 유료 응답의 인용 8개는 모두 원문과 일치했지만 과거 계획의 특징 목록을 reported_observation으로 분류한 1건이 거절됐습니다. 모델이 그럴듯하게 해석한 유형과 서버 측 출처 정책이 달랐고, 당시 출력 스키마는 이 조합을 허용했습니다. 예전 실패·사용량·원문은 수정하지 않았습니다.

앞서 입력에 실험 결과가 없으면 관찰 분류를 제외한 보완을 더 강화했습니다. 이제 claims 항목의 각 분기에서 분류뿐 아니라 source_refs의 출처 ID도 함께 제한합니다. 결과와 계획이 섞여 있어 관찰 분류가 허용되는 경우에도 계획을 관찰 근거로 인용할 수 없습니다. 입력에 출처별 allowed_claim_kinds도 명시합니다. 런타임의 출처 검사와 원문 일치 검사는 유지합니다.

중첩 anyOf를 사용하는 구조는 [OpenAI 공식 Structured Outputs 문서](https://developers.openai.com/api/docs/guides/structured-outputs)의 지원 범위에 맞췄습니다. 루트는 object이며 분기는 claims 배열 항목 안에 둡니다. 분기별 객체는 모든 필드를 required로 지정하고 additionalProperties=false를 사용합니다. 서버가 수정 스키마를 실제로 받아 생성하는지와 의미적 품질은 유료 재검증 전까지 미확인입니다.

독립 JSON Schema 검증기로 올바른 유형/출처 쌍은 허용하고 잘못된 쌍은 거절하는지 확인하며 실제 실패 응답도 변경 없이 재검사합니다. [수정 검증 보고서](../output/wiki-source-pair-fix-20261101/report.ko.md)를 참고하세요. 추가 API 호출은 하지 않았습니다.
