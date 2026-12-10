# Research Agent Knowledge

> **근거 기반 연구 지식 서비스** — 논문 근거와 실험 결과를 출처가 추적되는 지식으로 쌓아, 다음 실험을 고를 때 참고할 수 있게 합니다.

ML 실험을 자동화하는 [Research_Agent](https://github.com/Duho0120/Research_Agent)가 "다음에 무엇을 시험할지" 판단할 때 쓸 수 있도록 만든 **독립 서비스**입니다. Research_Agent와는 **선택 연동을 연결해 두었지만 기능이 미완성이고 종단 검증은 아직 하지 않았습니다.** 지식은 SQLite와 Obsidian 호환 위키에 저장합니다.

## Example

실험 질문을 자연어로 주면, 질문에 쓰인 단어가 달라도 관련 지식을 찾아 **원문과 적용 조건을 함께** 돌려줍니다.

| | |
|---|---|
| **질문** (Bike 수요 예측 실험) | "새로운 조작이 정말 도움이 됐는지 알려면 어떤 기준과 맞춰 봐야 할까?" |
| **검색 결과** | '대조군' 주제가 1순위로 회수됨 (질문에 "대조군"이라는 단어 없이, 임베딩 + FTS5 혼합 검색) |
| **함께 반환** | 원문 인용, 논문 주장과 우리 실험의 차이, 적용 조건, 경고(`reading_order_unverified` 등) |
| **하지 않는 것** | 논문의 방법을 현재 실험에 자동 전이하거나, 효과를 입증했다고 주장하지 않음 |

두 개 프로젝트(Bike 수요 예측, 인용 평가)에서 확인한 동작 사례이며, 일반 검색 정확도를 의미하지는 않습니다. 검증 절차는 [6단계 검증 안내](docs/six_stage_validation.md)를 참고하세요. 당시 실행 기록과 보고서 원본은 공개 범위에서 제외했습니다.

## Principles

- **출처를 섞지 않습니다.** 논문 주장 / 모델 해석 / 사용자 가설 / 사용자 보고 실험 결과를 구분합니다.
- **검증하지 않은 것을 검증했다고 말하지 않습니다.** 모델 분석 결과는 `analyzed_unverified`로 저장하고, 실패 이력은 덮어쓰지 않고 보존합니다.
- **현재 실험에 필요한 만큼만 읽습니다.** 실험 질문에 맞는 근거만 골라 0~3개의 개선 아이디어, 적용 조건, 기각 이유로 정리합니다.

## Features

| 영역 | 내용 |
|---|---|
| PDF 수집 | 페이지·영역별 추출, 원본 SHA256·좌표 보존, 텍스트 부족 시 Tesseract OCR |
| 표·그림 | pdfplumber 표를 JSON/CSV/영역 PNG로 저장 |
| 검색 | SQLite FTS5 + 임베딩 혼합 검색 |
| 지식 위키 | Obsidian 호환 Markdown 위키, LLM 변경안·버전 관리·상충 보존 |
| 승인·비용 통제 | 에이전트 요청은 승인 대기, 비용 한도·중복 요청 억제 ([정책](docs/runtime_research_policy.md)) |
| 결과 환류 | 가설 등록 → 실험 결과 연결 → 위키 재생성 |

## Quick Start (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[test,llm]"
.\.venv\Scripts\python -m pytest -q
```

```powershell
research-knowledge attach "C:\path\paper.pdf" --context examples/experiment_context.json --intent "현재 실험과 함께 분석"
research-knowledge export --vault vault      # Obsidian vault 생성
research-knowledge search "experiment results limitations"
```

Tesseract는 별도 설치 후 PATH 또는 `TESSERACT_CMD`로 지정합니다. 외부 모델 분석은 명시적 opt-in(`--external`)이며 API 키는 환경변수로만 전달합니다.

## Verification Scope

| 구분 | 상태 |
|---|---|
| 로컬 테스트 | 전체 실행 710개 통과·2개 건너뜀·5개 실패(실패 한도에서 중단, 2026-12-10 기준). 실패는 PDF 확보·분류 연결과 선별값 fixture 쪽이며 숨기지 않고 남겼습니다. 11월 6단계 검증에서는 415개가 통과했습니다. 구조·동작 검증이며 검색 품질이나 인용 정확도 보증은 아님. 공개 범위는 [Public source scope](docs/PUBLIC_SOURCE_SCOPE.md) 참고 |
| 실제 모델 검증 | 두 주제(Bike, 인용 평가)에서 gpt-5.5 위키 갱신 확인. 새 API 비용 합계 약 $0.25 (추정). 실행 기록 원본은 공개하지 않음 |
| 실패 이력 | 첫 호출의 ID 형식 오류를 보존하고 스키마를 수정한 뒤 재검증 |
| Research_Agent 연동 | **연결은 했으나 미완성, 종단 검증 안 함.** 논문 확보부터 다음 실험 반영까지 이어진 동작은 검증되지 않았음 |
| 한국어 인용 평가 정확도 | 미측정 |
| 수식 인식·그래프 수치 복원 | 지원하지 않음 |

## Docs

- [논문만 채택 + 시험 가치 정책](docs/paper_only_trial_value.md)
- [실험 개선 인사이트](docs/insights.md)
- [LLM 위키 관리](docs/llm_wiki.md)
- [런타임 조사 정책](docs/runtime_research_policy.md)
- [독립 실행 절차](docs/standalone_workflow.md)
- [공개 범위와 검증 상태](docs/PUBLIC_SOURCE_SCOPE.md)
- [개발 기록 (이전 README)](docs/DEVELOPMENT_LOG.md)
