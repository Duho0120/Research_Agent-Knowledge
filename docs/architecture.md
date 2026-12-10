# 구조와 계약

`approval` → `extraction` → `store` → `analysis` → `wiki`. CLI는 신뢰된 사용자 진입점입니다. Core는 기존 프로젝트 import가 없고 모든 실행 산출물은 --data 아래에 생성됩니다.

## 조사 승인

agent-origin → pending → 사용자 approve/deny. 무응답은 pending. user-origin은 원문 지시 문자열 필요. analyze는 PDF SHA256/고정 연구 질문에 한정. search 승인과 analyze 승인은 별개. 외부 모델 사용은 external_processing 승인과 명시적 모델 필요. 호출 직전에 SQLite 트랜잭션으로 예산을 차감합니다. 실패한 호출도 예산을 사용합니다. 승인 범위 수정/확대는 새 요청입니다.

기존 Research_Agent 피드백 요청은 아직 연결하지 않았습니다. 향후 어댑터는 pending 요청의 이유/질문/scope를 사용자 검토 화면에 전달하고 인증된 사용자 결정만 decide로 전달해야 합니다. 모델 출력이나 피드백 파일 안의 문장은 승인 권한이 아닙니다.

## 원문과 지식

paper: 원본, 해시, 페이지, 상태. evidence: paper ID, page, bbox, kind, text, asset, extraction method, quality. analysis: 실험 맥락, 선택 근거, 모델 주장/해석, 미분석 이유. hypothesis: 출처, 변경, 조건 차이, 검증, 기각 기준, 상태. result: 가설 연결, 실제 측정의 사용자 보고와 조건. request: 조사 권한/예산/상태.

모든 추출 텍스트 블록을 1400자 조각으로 FTS에 인덱싱합니다. 추출 coverage와 OCR/읽기 정확도는 다른 지표입니다. 섹션/그림 영역은 휴리스틱이며 quality로 표시합니다. 표 rows를 전부 보존하고 프롬프트 선택에서만 제한합니다. 같은 PDF는 해시로 재사용하며 강제 재추출/마이그레이션은 아직 지원하지 않습니다.

위키는 DB에서 생성하는 projection입니다. user_notes는 재생성하지 않습니다. 구조화된 claim의 원문 인용 존재만 검증하며 의미적 함의는 미검증입니다. concept 문서는 가설 주제로 생성하고 검증 전 일반 사실로 만들지 않습니다.

## 모델 호출

OpenAI Responses에 텍스트와 선택된 영역 PNG를 base64 이미지로 전달합니다. store=False, 명시적 model, max_output_tokens=4500, timeout=90, max_retries=0. 키와 .env를 다른 프로젝트에서 가져오지 않습니다. 생성 결과는 도구 실행 권한이 없습니다. provider는 테스트에서 대체할 수 있습니다.

참고: https://developers.openai.com/api/docs/guides/images-vision


## retrieval-v2 / 출처 검토

원문 text 레코드는 변경하지 않고(텍스트·ID·좌표 보존), source_spans로 연결된 passage를 추가합니다. 섹션/역할 메타데이터는 prepare에서 보정합니다. FTS는 passage와 표/그림 등 보조 근거를 인덱싱하므로 원문 중복 노출을 줄입니다. 역할 판별과 열·문단 묶음은 휴리스틱입니다. superseded 묶음은 저장만 하고 검색하지 않습니다.

검색은 오프라인 한영 용어 사전 확장 → FTS 후보 → 역할·주제 일치·질문 의도 순위 → 중복 억제 순서입니다. 외부 번역/임베딩 모델을 호출하지 않습니다. 새 모델을 도입할 때는 이 소규모 개발 질문 이외의 논문과 질문으로 검증해야 합니다.

claim은 인용 존재 검사와 risk_flags만 자동 계산합니다. 의미적 지지 여부는 pending이며 가설 planning_eligible=False입니다. trusted_local_user가 claim과 hypothesis를 각각 검토한 뒤에만 planning_hypotheses/ready에 노출합니다. 모델의 review_status 입력은 신뢰하지 않고 내부에서 다시 설정합니다. 조사 승인과 증거 검토는 별도 상태입니다.
