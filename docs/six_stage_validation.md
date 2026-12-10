# 6단계 연결 전 검증 · 2026-11-01

이번 구현은 기존 연구 에이전트를 변경하지 않는 별도 저장소용입니다. 승인 범위와 비용을 분리합니다.

## 추가한 기능

- spending.Budget: SQLite 트랜잭션으로 호출 전 최대 비용을 예약합니다. 실제 사용량과 비용을 기록하고 미확인 과금은 다음 호출을 막습니다. 이번 실행 총액은 $2 이하이며 1달러=2,000원의 보수적 예산 가정에서 4,000원입니다. 이 값은 실시간 환율이 아니며 약 5,000원 요청에 여유를 둔 내부 한도입니다. 이전 유료 사용량은 이번 한도에 새로 더하지 않습니다.
- BudgetedLLM: gpt-5.5, 출력 4,000토큰, 직렬화 입력 60,000 UTF-8 bytes 이하로 제한합니다. 입력 bytes와 추가 여유를 이용해 토큰별 최대 요금 예약을 계산합니다. 실제 토큰·모델·서비스 등급은 기존 ledger와 공유 예산에 기록합니다.
- acquisition: arXiv/ACL 공개 식별자 해석, 지정된 공개 학술 호스트의 HTTPS 다운로드, 리디렉션 호스트 검사, PDF 형식/암호화/크기 검사, SHA256 중복 및 출처 URL·버전 정보 기록. 일반 DOI가 모두 공개 원문으로 해석되는 것은 아닙니다.
- semantic: text-embedding-3-small, 4,000-byte 단위의 명시적 분할, 실제 임베딩 벡터와 코사인 유사도, FTS5 순위와 RRF 결합, 모델+텍스트 해시 캐시, 프로젝트 격리, 임베딩 도중 원문 변경 시 차단. 임베딩은 검색 표현용이며 고비용 종합/판단 모델을 대신하지 않습니다.
- prepare_semantic_context: 혼합 검색 결과와 원문·경고·판단 이력을 다음 회차 참고 입력으로 전달합니다. 의미 검색 역시 관련성 후보이며 충분성·의미적 지지·실행 승인을 대신하지 않습니다.

## 독립 사용

```powershell
.\.venv\Scripts\python -m research_knowledge oa-resolve 10.18653/v1/2023.emnlp-main.398
# 정확한 URL에 대한 외부 search 요청을 생성/승인한 뒤:
.\.venv\Scripts\python -m research_knowledge --data data/case oa-fetch https://aclanthology.org/2023.emnlp-main.398.pdf --request R-ID
# 다운로드 파일의 로컬 추출·등록은 기존 ingest/등록 경로 또는 승인된 runner를 사용합니다.
.\.venv\Scripts\python -m research_knowledge --data data/case semantic-search "다른 표현으로 된 현재 질문" --project PROJECT --intent "선택 기록·질문을 외부 임베딩 처리하는 비용과 전송 승인" --local-app-data C:\Users\USER\ResearchAgent --credential-source environment
```

oa-fetch는 외부 검색 요청의 질문과 URL이 정확히 같아야 합니다. agent 기원 요청은 pending입니다. semantic-search는 외부 임베딩 전송의 신뢰된 사용자용 명시 실행이며 자동으로 일반 memory-search에 숨겨 넣지 않았습니다. 원문·기록은 OpenAI에 전송되므로 미래 통합에서도 사용자 허가 범위에 들어가야 합니다.

## 검증 자료

[진행·결과 보고서](../output/six-stages-20261101/report.ko.md), [실제 공개 원문 확보](../output/six-stages-20261101/public-preflight/result.json), [전체 로컬 테스트](../output/six-stages-20261101/full-tests.xml).

모의 임베딩 테스트는 캐시·격리·순위 계산·오래된 출처 차단을 검증하며 실제 모델의 의미 검색 품질 증거가 아닙니다. 실제 임베딩/생성 검증은 별도 전송 승인과 공유 예산 내에서 실행합니다.

## 사용자가 판단할 지점

1. 향후 의미 검색도 문서와 질문을 외부 API로 보내도 되는가? 로컬 임베딩 모델은 아직 제공하지 않습니다. 현재 외부 임베딩은 명시 실행이고 저비용 검색 모델을 사용합니다.
2. 공개 원문을 못 얻으면 보류/사용자 첨부로 갈 것인가? 현재는 지원 저장소와 공개 URL만 처리하고 유료벽을 우회하지 않습니다.
3. 실제 위키 모델 출력에서 의미적 출처 지지와 상충 해소를 얼마나 사람이 검토할 것인가? 구조 검사 통과는 정답 보장이 아닙니다. 기존 연구 에이전트 자동 적용 권한은 이번에 주지 않습니다.
4. 다른 과제에서의 일반성: Bike와 인용 평가 두 사례는 범용성의 제한된 근거이며 모든 과제에 대한 성능 보장이 아닙니다. 이미지·소재 등 추가 실제 사례는 추후 품질 검증 대상입니다.
5. 토큰 효율화: 이번에는 기능/비용 계측·예산 중단을 구현합니다. 압축·읽기 절감·모델 대체에 의한 효율 개선을 주장하지 않습니다.
