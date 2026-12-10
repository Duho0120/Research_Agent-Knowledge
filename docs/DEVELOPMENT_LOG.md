# 개발 기록 (이전 README)

> 이 문서는 이전 README에 쌓인 날짜별 개발 기록입니다. 프로젝트 소개와 현재 검증 상태는 [README](../README.md)를 보세요. 일부 링크가 가리키는 실행 기록(output/)은 공개 범위에서 제외되어 열리지 않을 수 있습니다.

> Public development snapshot: see [included data, integration and test status](PUBLIC_SOURCE_SCOPE.md).

# Research Agent Knowledge

## 논문만 채택 + 현재 실험의 시험 가치 (2026-11-02)

수업 보고서 등 비논문 자료의 채택을 차단하고, 자료 신원·적용 가능성·현재 실험에서 시험할 가치를 구분합니다. 제안에는 별도 시험 가치 판단이 필요하고 기존 비판 검토도 이를 재검토합니다. 과거 기록은 보존하며 새 정책 재검토 대상으로 표시합니다. [정책·CLI·검증 범위](paper_only_trial_value.md)를 먼저 확인하세요. 구형 계획/실행 CLI는 새 정책 우회를 막도록 차단했으며 기존 연구 에이전트·AWS는 변경하지 않습니다.

논문 근거와 실험 결과를 연결하는 독립 연구 지식 서비스. 기존 Research_Agent / Final_Project를 수정하거나 실행하지 않습니다.

## 논문 기능 운영 정책 (2026-11-01)

요청당 700원·KST 하루 5,000원 공유 한도, 이벤트 기반 조사 필요성·중복 요청 억제, 중요 위키/실험안 변경 검토, 승인된 분야 간 대체 탐색을 추가했습니다. [정책 안내](runtime_research_policy.md), [구현·검증 결과](../output/research-policy-20261101/report.ko.md)를 확인하세요. 기존 에이전트 연결은 하지 않았으며 이번 추가 API 호출은 없습니다.

## 연결 전 6단계 실제 검증 (2026-11-01)

[최종 결과·비용·결정할 정책](../output/six-stages-20261101/report.ko.md)과 [사용 안내](six_stage_validation.md)를 먼저 보세요. 실제 gpt-5.5 위키 갱신·두 주제 검증, 지원 공개 저장소의 원문 확보·등록, 실제 임베딩 혼합 검색·다음 실험 준비를 격리 환경에서 확인했습니다. 전체 테스트 415개 통과. 실패 이력과 미측정 효과는 보존하며 기존 연구 에이전트에는 연결하지 않았습니다.

## LLM 위키 관리 계층 (2026-10-31)

주제 지식의 변경안 생성·버전 관리·상충 보존·RAG 연결을 추가했습니다. [사용 방법과 검증 범위](llm_wiki.md), [실제 기록을 이용한 로컬 시연](../output/llm-wiki-20261031/README.ko.md)을 확인하세요. 로컬 작성과 실제 모델 합성의 출처를 구분하며 모델 합성은 별도 승인·유료 검증 대상입니다.

## 연결 전 독립판 검토 (2026-10-31)

[현재 사용 절차·구현 범위](standalone_workflow.md)와 [완성본 검토 자료](../output/standalone-knowledge-20261031/final/README.ko.md)를 먼저 확인하세요. 실제 유료 계획·검토 결과를 복사해 다음 회차 RAG·필요 기반 입력·Obsidian 내보내기까지 검사합니다. 이번 로컬 재사용에는 새 API 호출이 없습니다. 원래 연구 에이전트 연결·실험 실행은 하지 않았습니다.

아래는 단계별로 누적된 구현 설명입니다. 이전 0.1 시점의 미구현 설명과 최신 경로를 구분하세요. Crossref 메타데이터 검색은 구현됐으며 자동 원문 다운로드는 별도 범위입니다.

## 현재 권장 경로: 실험 개선 인사이트

실험 질문에 필요한 근거를 읽고 0~3개 아이디어·적용 조건·기각 이유를 지식화합니다. 전체 논문 분석은 필수 선행 단계가 아닙니다. 특정 대회의 월별 비교 등은 공통 절차로 요구하지 않습니다. [사용 방법과 한계](insights.md), [최신 구현 결과](../output/insight-workflow-20261029/report.ko.md)를 참고하세요.

아래의 기존 전체 분석/검토 경로와 고정 Bike 실행기는 선택적으로 보존합니다.

여러 논문 근거 종합과 읽기 깊이 구분: [구현 안내](multi_paper.md), [원문 읽기·검증 결과](../output/multi-paper-20261030/report.ko.md).

필요 기반 등록·재검색: [설계](need_driven_literature.md). 논문 발견은 읽기 순서가 아니며, 현재 실험 질문에 맞는 자료만 선택합니다.

## 0.1 구현 범위

- PDF 전체를 페이지/영역별로 추출하고 원본 SHA256, 좌표, 추출 방식과 경고를 보존합니다.
- 텍스트 추출이 부족하거나 이미지 영역이 큰 페이지에 Tesseract OCR을 시도합니다.
- pdfplumber 표를 JSON/CSV/영역 PNG로 보존합니다. 그림은 캡션 주변/근접 이미지로 추정합니다.
- 수식 후보를 보존합니다. 정확한 수식 인식이나 그래프 수치 복원을 보장하지 않습니다.
- SQLite와 FTS5 검색을 사용합니다. 임베딩/Chroma는 아직 사용하지 않습니다. 한영 의미 검색은 후속 범위입니다.
- 옵시디언 호환 Markdown 위키와 원문/이미지 링크를 생성합니다. 앱을 실행하지 않아도 동작합니다.
- 선택적 OpenAI Responses 어댑터: 텍스트+관련 영역 이미지, 명시적 모델/허용 설정 필요.
- 논문 주장, 모델 해석, 사용자 가설, 사용자 보고 실험 결과를 분리합니다.
- 에이전트 요청은 승인 대기. 사용자의 직접 첨부/지시만 해당 범위에서 자동 승인됩니다.

## 설치 (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[test,llm]"
.\.venv\Scripts\python -m pytest -q
```

Tesseract는 별도 설치 후 PATH 또는 `TESSERACT_CMD` 환경변수로 지정합니다. 기본 언어는 eng이며 `--language eng+kor`는 해당 언어팩 설치가 필요합니다. 미설치/시간초과/빈 OCR 결과는 상태와 경고로 남깁니다. OCR confidence는 정확성 확률이 아닙니다.

다른 프로젝트의 .env/키를 읽지 않습니다. 실행 데이터, vault, PDF와 키는 .gitignore로 제외합니다. 패키지는 pyproject.toml의 호환 범위를 사용하며 tested-versions.txt에 검증 환경을 남깁니다.

## 사용자 직접 첨부 (외부 API 없이)

```powershell
research-knowledge attach "C:\path\paper.pdf" --context examples/experiment_context.json --intent "이 논문을 현재 실험 피드백과 함께 분석해줘"
research-knowledge export --vault vault
research-knowledge search "experiment results limitations"
```

외부 모델이 꺼진 경우 상태는 `not_analyzed`이며 검색 근거만 제공합니다. 기본 문장을 실제 분석처럼 만들지 않습니다. `examples/experiment_context.json`을 실제 실험 맥락으로 바꾸세요. 연구 질문은 승인 범위에 고정됩니다.

옵시디언에서 `vault`를 기존 폴더로 열면 README부터 논문/근거/가설/결과를 탐색할 수 있습니다. 자동 파일은 재생성되므로 사용자 메모는 `vault/user_notes/`에 작성하세요. 사용자 메모 자동 수집, 양방향 동기화, 별도 옵시디언 플러그인은 아직 없습니다.

## 에이전트가 먼저 필요성을 판단한 경우

```powershell
research-knowledge request --origin agent --pdf "C:\path\paper.pdf" --question "승인받을 연구 질문" --reason "실험 정체와 기존 시도"
# 위 명령이 반환한 R-...를 사용합니다. pending 상태에서는 ingest가 차단됩니다.
research-knowledge approve R-... --note "사용자: 이 범위의 조사 승인"
research-knowledge ingest "C:\path\paper.pdf" --request R-...
# 거절하려면 approve 대신 deny. 응답이 없으면 pending 상태 유지.
```

승인/직접 첨부/--origin user 명령은 신뢰된 사람용 CLI입니다. 외부 에이전트에 approve나 --origin user 권한을 노출하면 안 됩니다. 아직 인증된 사용자 피드백 UI/API에 연결되지 않았으므로 CLI 경계 자체를 다중 사용자 보안으로 주장하지 않습니다. 승인 변경은 새 요청으로 수행합니다. PDF 해시, 질문, 외부 처리 허용, 모델, 호출/이미지 예산을 고정하고 SDK 자동 재시도를 끕니다.

`request --operation search`는 외부 검색 승인 의사를 기록할 수 있지만 0.1에는 실제 arXiv 검색/다운로드 실행기가 없습니다. 기존 지식 검색 명령 `search`는 로컬 자료만 검색합니다.

## 실제 LLM/Vision 분석 (명시적 opt-in)

```powershell
$env:OPENAI_API_KEY = "본인 키를 환경변수로 설정"
research-knowledge attach "C:\path\paper.pdf" --context examples/experiment_context.json --intent "지정 모델로 이 논문과 실험 맥락 분석 승인" --external --model YOUR_VISION_CAPABLE_MODEL --max-calls 3 --max-images 2
```

호출별 토큰·시간과 저장된 단가에 따른 추정 비용을 기록합니다. 실제 청구 금액과는 구분합니다. 호출/이미지 수와 출력 토큰 상한은 비용 상한 금액을 보장하지 않습니다. 현재 선택 근거는 FTS5 상위 10개, 각 2400자 이내로 프롬프트를 구성합니다. 전체 원문 저장 범위와 모델이 실제 읽은 범위를 구분합니다. 관련 이미지가 검색되지 않으면 이미지 없이 분석합니다. 원문은 명령이 아닌 데이터로 처리하고 모델에 실행 도구를 제공하지 않습니다.

출력은 원문 인용의 존재, 근거 ID 범위, 가설 필드를 검사합니다. 인용이 주장을 뒷받침하는지, 수치와 해석이 올바른지까지 자동 검증했다고 주장하지 않습니다. 결과 상태는 `analyzed_unverified`입니다. 모델/API 오류는 `failed`로 저장하고 가설로 채택하지 않습니다. 네트워크가 없는 테스트는 fake provider를 사용하며 실모델 품질 검증이 아닙니다.

## 실험 결과 환류

사용자가 제공한 가설은 `hypothesis` 명령으로 등록합니다 (`--help` 참조). 생성 주체는 `user_provided_not_model_generated`로 표시합니다. `result` 명령은 비교 조건을 포함한 JSON 측정 파일을 받아 결과를 연결합니다. 성공/실패 이력을 덮어쓰지 않으며 결과는 해당 조건의 사용자 보고로 남습니다. `export`로 위키를 다시 생성하세요.

## 후속 범위

자동 논문 탐색/다운로드, 인증된 피드백 승인 연결, 기존 실험 루프 어댑터, 한영 의미 검색, 정밀 레이아웃/수식 복원은 후속 범위입니다. 1차는 독립 CLI와 저장 계약을 검증합니다. 기존 에이전트와 배포 환경은 변경하지 않습니다.

## 실제 PDF로 오프라인 데모

```powershell
.\.venv\Scripts\python scripts/run_demo.py --pdf "C:\path\paper.pdf" --intent "첨부 논문으로 로컬 테스트 진행"
```

`output/demo-report.md`에 처리 지표, 승인 전 차단, 원문 근거와 영역 이미지 예시가 생성됩니다. `vault/README.md`부터 위키를 확인할 수 있습니다. 여러 번 실행하면 별도의 승인 요청/분석 기록은 추가되지만 원문과 근거는 해시로 재사용합니다. 가설/실험 환류는 단위 테스트에서 명시적인 fixture로 검증하며 실제 성능 개선으로 보고하지 않습니다.

## 근거 품질 개선 (retrieval-v2)

저장된 원문 블록은 그대로 두고 페이지·섹션·열·역할 경계를 지키는 문맥 묶음을 추가했습니다. 묶음마다 원문 ID·문자 범위·좌표를 보관합니다. 일반 문장을 섹션 제목으로 잡는 문제를 줄였으며 제목·참고문헌·도식 라벨·저자 설명은 기본 검색에서 제외합니다. 참고문헌을 명시한 질문은 해당 자료도 검색합니다.

한국어 질문은 `src/research_knowledge/glossary.json`의 공개된 한영 용어 사전으로 확장합니다. 일반 번역이나 임베딩 의미 검색이 아닙니다. 지원하지 않는 한국어 전문용어는 결과가 없을 수 있으며 `query-plan`으로 확장 내용을 확인할 수 있습니다. 검색 점수는 자체 순위 점수이며 정확도나 확률이 아닙니다.

```powershell
research-knowledge --data data/verified-demo prepare P-YOUR_PAPER_ID
research-knowledge --data data/verified-demo search "라벨 스무딩이 정확도에 미치는 영향은?"
research-knowledge query-plan "학습률과 워밍업 설정"
```

새 첨부는 문맥 묶음을 자동 생성합니다. 기존 저장소는 `prepare`로 변환하세요. 이전 원문 ID는 유지하고, 변경된 이전 묶음은 인용 보존을 위해 superseded로 남기되 검색에서 제외합니다.

### 조사 허가와 출처 검토는 다릅니다

`approve`는 논문 조사를 실행할 허가입니다. 인용문이 존재하는지 검사해도 그 해석이 맞다고 보장할 수 없습니다. 모델이 만든 주장/가설은 모두 `pending_evidence_review`로 저장하고 자동 계획 반영을 막습니다. 보장/전면 일반화 표현과 인용에 없는 숫자는 추가 검토 신호를 붙입니다. 자동 의미 검증을 구현한 것은 아닙니다.

`review`는 신뢰된 로컬 사용자가 원문 지지와 적용 가설을 확인한 뒤 쓰는 명령입니다. 주장과 가설을 각각 승인해야 `ready` 목록에 나타납니다. 이 목록이 향후 계획 어댑터가 사용할 경계입니다. 모델이나 일반 에이전트에 `approve`, `review`, `--origin user` 권한을 노출하면 안 됩니다. 인증된 사용자 피드백 화면 연결은 여전히 후속 범위입니다.

```powershell
research-knowledge review A-ANALYSIS_ID --claims C-1 --hypotheses H-HYPOTHESIS_ID --decision approve --source-checked --note "원문 조건·해석과 실험 적용 계획 확인"
research-knowledge ready
```

사용자 검토도 실험적 사실 검증을 뜻하지 않습니다. 승인된 가설은 아직 untested이며 실제 결과는 별도로 등록합니다. 거절/수정 검토 이력도 유지합니다.

### 같은 논문으로 전후 비교

```powershell
.\.venv\Scripts\python scripts/compare_retrieval.py
```

기본 입력은 이전 데모 `data/verified-demo`이며 읽기 전용입니다. 사본 `data/retrieval-v2`와 `vault-retrieval-v2`를 만들고 `output/retrieval-comparison.md`에 결과를 저장합니다. 개발용 질문을 사용한 소규모 검색 검증이며 일반화 성능이나 답변 정확도를 보장하지 않습니다.

## 사용량·비용 추적과 계획 검토 (2026-10-27)

기능을 완성하고 실제 품질을 검증한 뒤 토큰 효율화를 진행합니다. 지금은 기준 사용량을 측정합니다. 고비용 모델을 저비용 모델로 대체하지 않습니다.

```powershell
# 기본은 로컬 앱 저장 키. 값은 출력하지 않습니다.
research-knowledge local-app-info --local-app-data C:\Users\USER\ResearchAgent

# 환경 키를 사용하려면 명시적으로 선택합니다. 자동 fallback이나 .env 가져오기는 없습니다.
research-knowledge --data data/my-case analyze P-PAPER --request R-REQUEST --context context.json --external --local-app-data C:\Users\USER\ResearchAgent --credential-source environment --visual-evidence E-FIGURE

research-knowledge --data data/my-case usage --request R-REQUEST --format markdown --output usage.md
research-knowledge --data data/my-case usage --paper P-PAPER
research-knowledge --data data/my-case usage --experiment EXPERIMENT-ID
```

`usage` 원장은 호출 전에 예산 예약과 같은 트랜잭션에서 저장합니다. 캐시 재사용은 별도 이벤트입니다. 호출 실패·중단·잘못된 JSON도 기록하며, 응답 사용량이 없으면 `집계되지 않음`입니다. 요청·논문·실험·단계·응답 모델별 집계를 제공합니다. 캐시 토큰은 입력에, 추론 토큰은 출력에 포함되므로 추가 합산하지 않습니다. 이미지 사용량을 임의로 별도 추산해 더하지 않습니다.

비용은 실제 응답 모델과 서비스 등급에 맞는 저장 단가로 추정합니다. 현재 확인한 단가는 OpenAI gpt-5.5 표준 API(2026-10-27)이며 장문 할증을 반영합니다. 알 수 없는 모델·서비스 등급·캐시 쓰기 과금은 추정하지 않습니다. 단가 출처·기준일과 비용 계산 내용을 원장에 보관합니다. 청구 확정액이나 과거 대화/웹 탐색 비용을 나타내지 않습니다. SDK 재시도는 꺼져 있습니다.

```powershell
research-knowledge --data data/my-case plan H-HYPOTHESIS --state examples/planning/bike-state-snapshot.json --assessment examples/planning/bike-assessment-hold.json
research-knowledge --data data/my-case list plan
# 다음 두 명령은 신뢰된 사용자의 실제 검토 후에만 실행합니다.
research-knowledge --data data/my-case plan-review PL-PLAN --state current-state.json --decision approve --note "원문 조건과 단일 변경, 비교 조건, 사용자 방향을 확인"
research-knowledge --data data/my-case plans-ready --state current-state.json
```

예시는 과거 Bike 사본의 **보류** 판단입니다. `plan`은 명시적 적합성 평가 입력을 저장하며 자동 LLM 심사나 학습 실행기가 아닙니다. 실행 후보에는 출처 검토와 별도 계획 검토가 모두 필요합니다. 원래 상태의 축·시도 이력·기준 코드·사용자 인사이트는 변경하지 않습니다. 알 수 없는 사용자 인사이트 상태를 빈 목록으로 취급하지 않습니다. 제안 승인 후에도 상태 또는 출처 검토가 바뀌면 다시 확인합니다. 원래 에이전트의 축 전환 어댑터는 아직 연결하지 않았습니다.

`export`는 사용량 보고서와 계획을 Obsidian/Markdown 위키에 투영합니다. 실제 고비용 API 결과와 남은 한계는 로컬 `output/bike-live-20261027/report.ko.md`에 있습니다. 키는 새 저장소에 복사하거나 기록하지 않습니다.

## 후속 정독·탐색·비판 검토·격리 감사

- `analyze --coverage full_text`는 전체 저장 원문 블록(native/OCR)을 전달하며 문자·블록·페이지 범위를 기록합니다. 250,000자보다 큰 입력은 잘라서 보내지 않고 명시적으로 차단합니다. 큰 문서의 페이지 배치 분석은 후속 범위입니다. 입력 범위는 의미 검증 또는 증명 검증이 아닙니다.
- 새 OpenAI 분석기는 strict JSON Schema로 paper-only 주장, 현재 실험 해석, 구조화된 논문 검토와 추가 확인 필요 사항을 구분합니다. 기존 분석 기록과 캐시는 별도 버전으로 보존합니다.
- `discover`는 승인된 질문으로 Crossref 서지를 검색합니다. `screen`은 고비용 모델로 발견된 후보만 선별합니다. 서지 후보는 본문 미열람으로 유지합니다. 후보 PDF의 자동 확보·첨부까지 연결한 것은 아닙니다.
- `critique`는 전체 주장·근거·적용 계획을 고비용 모델이 비판적으로 검토합니다. 이 결과는 모델 해석이며 사람의 출처 승인이나 원래 에이전트의 실행 승인이 아닙니다.
- `list reading_need`로 추가 확인 대기열을 볼 수 있습니다. 이 대기열이 외부 검색을 자동 허가하지 않습니다.
- `audit-protocol`과 `audit-run`은 사용자가 요청한 독립 검증 감사 전용입니다. 원래 에이전트 연결·제출·개선 축 변경은 없습니다. 실제 검토가 candidate를 권고하고 프로토콜/데이터/모델 해시가 일치할 때만 고정 두 후보를 비교합니다. 관찰은 별도 audit_learning에 보존하고 논문 사실로 승격하지 않습니다.
- `attach`와 `ingest`의 `--ocr-runtime .tools/ocr`로 독립 Tesseract를 명시할 수 있습니다. 실행 프로세스 안에서만 경로·언어팩을 선택하고 종료 시 복원합니다. 한 줄 이미지의 OCR 모드와 실제 문서 기본 모드를 구분합니다.

```powershell
research-knowledge --data data/case analyze P-PAPER --request R-REQUEST --context context.json --external --local-app-data C:\Users\USER\ResearchAgent --credential-source environment --coverage full_text --visual-evidence E-FIG1 E-FIG2 E-FIG3
research-knowledge --data data/case discover --request R-SEARCH --query "승인된 질문과 동일한 검색문" --limit 5
research-knowledge --data data/case screen D-DISCOVERY --request R-SEARCH --context context.json --local-app-data C:\Users\USER\ResearchAgent --credential-source environment
research-knowledge --data data/case critique A-ANALYSIS --request R-ANALYSIS --context protocol.json --local-app-data C:\Users\USER\ResearchAgent --credential-source environment
```

`R-SEARCH`는 외부 검색/선별 범위, `R-ANALYSIS`는 해당 PDF와 연구 질문 및 호출/이미지 한도에 대해 사용자 승인을 받아야 합니다. 에이전트 요청은 여전히 pending에서 시작합니다. 외부 호출 전 사용량 예약을 남기고 SDK 자동 재시도는 없습니다.

`python scripts/run_bike_next.py`는 미리보기만 출력합니다. 유료 실행 플래그는 사용자 승인이 확인된 경우에만 사용합니다. `scripts/run_bike_audit.py`는 완료된 실제 분석·비판 검토가 없으면 중단합니다. 실제 상태와 검증 범위는 `output/bike-next-20261027/report.ko.md`를 참고하세요.


## 질문 중심 활용 2~4단계

구현과 범위: [need_workflow](need_workflow.md). 격리된 실제 원문/가상 실험 시연: [검토 자료](../output/need-workflow-20261031/report.ko.md). 실제 LLM 유료 검증·기존 에이전트 연결·실험 실행은 이번 작업에 포함하지 않았습니다.


## 공통 규칙의 주제 독립성 점검

[경계 문서](domain_boundaries.md)와 [점검·Bike 검증 결과](../output/domain-audit-bike-20261031/report.ko.md)를 참고하세요. 공통 검색/프롬프트/프로토콜 식별을 점검하고 수정했습니다. Bike 실제 응답은 계약 불일치로 격리했으며 유효한 실행 계획으로 승인하지 않았습니다.


## 질문 기반 자동 탐색과 전체 흐름

[구현 흐름도·단계별 CLI·실제 검증 범위](question_led_search_flow.md)를 참고하세요. 질문별 검색어 생성 → 공개 후보 등록·선별 → 허용 원문 확보 → 필요한 부분 읽기 인계까지 별도 저장소에서 진행합니다. 기존 연구 에이전트 연결은 아직 하지 않았습니다.


## 전체 맥락 확인 → 질문별 심화 독해 → 계획·위키·회차 재사용

[독해·적용 관문과 CLI](reading_context_gate.md)를 추가했습니다. 부분 아이디어와 실험 적용 판단을 구분하고, 논문 기법 제안에는 출처가 유지된 맥락 지도와 현재 질문의 심화 독해를 요구합니다. 실제 모델 검증과 합성 구조 검증의 범위는 단계별 보고서에 구분합니다.
