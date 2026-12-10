# 여러 논문에서 실험 아이디어 종합하기

단일 논문의 insight 경로와 별도로 synthesis.py를 추가했습니다. 코퍼스는 2~5편의 명시적인 논문·근거 목록이며, 자동 무제한 탐색기가 아닙니다. 주제나 대회 전용 프로토콜을 요구하지 않습니다. 이 변경은 읽기/근거 종합의 기능 구현이며 토큰 압축·모델 경량화·절감 효과 측정은 아닙니다.

## 읽기 단계와 충분성

- overview만 있는 논문은 관련성 선별용입니다. use 판정이나 적용 아이디어의 근거로 바로 올릴 수 없습니다.
- method, evaluation, limits 근거도 선택돼야 아이디어를 검토할 자료가 있는 상태가 됩니다. evaluation은 경험적 비교 또는 해당 논문의 이론적 검증 등을 의미하며 모든 논문에 특정 실험 표를 요구하는 것은 아닙니다.
- 역할 표시는 선택한 근거의 위치 맵입니다. 원문을 실제로 이해했거나 의미적으로 충분하다는 증명은 아닙니다. 모델은 실제 본문을 보고 use/read_more/not_relevant를 판단합니다.
- 충분하지 않으면 typed deeper_reading/source_review/paper_search 요청을 남깁니다. 새 페이지를 자동 전송하거나 추가 유료 호출하지 않습니다. 확대할 때는 새 코퍼스·승인 범위가 필요합니다.

## 종합과 검토

모든 논문을 유용하다고 강제하지 않습니다. 아이디어는 0~3개이며 단일 출처 또는 다중 출처로 표시합니다. 논문별 역할(방법/조건/반대 근거/평가)을 설명하고, 논문 간 보완·충돌·조건부 제한·중복 관계에는 양쪽 출처를 인용합니다. 동일 PDF 및 같은 work_key의 판본을 독립 지지로 중복 사용하지 못하게 했습니다. work_key는 명시 입력이며 완전한 자동 판본 식별기는 아닙니다.

후속 검토에서 keep하려면 아이디어에 기여한 모든 논문을 검토 인용에 포함해야 합니다. 인용 문자열 검사는 의미 지지 검증을 대신하지 않습니다. 자동 NLI 검증기는 구현하지 않았습니다. 그림은 이 다중 논문 버전에서 외부 모델에 보내지 않으며, 그림만으로 확인 가능한 핵심 내용은 더 읽기/불확실로 남겨야 합니다. 기존 단일 논문 Vision 경로는 보존합니다.

## 승인·비용·기억

synthesize는 단일 PDF 해시를 가짜로 재사용하지 않고 source_manifest에 코퍼스·질문·선택 근거 해시를 묶습니다. agent 요청은 pending이고 모델/호출 수/이미지 수를 고정합니다. 종합 1회와 아이디어가 있을 때 검토 1회, 최대 2회입니다. 자동 재시도와 실행은 없습니다. 공동 호출 비용은 요청 단위로 한 번 집계하며 개별 논문 비용으로 임의 분배하지 않습니다. 원장에는 함께 사용한 paper_ids를 남깁니다.

검토된 아이디어와 기각/불충분 이유를 Obsidian과 프로젝트 FTS5에 연결했습니다. 원문/선택 범위가 바뀌면 오래된 지식은 재검색에서 제외합니다. 원래 에이전트·사용자 피드백 UI·일반 실험 코드 생성/실행은 연결하지 않습니다.

## 명령

```powershell
research-knowledge corpus-prepare --context context.json --papers papers.json
research-knowledge synthesis-request PC-... --origin agent --model gpt-5.5
# 다음 단계는 실제 사용자의 전송/유료 범위 승인 이후에만 실행합니다.
research-knowledge approve R-... --note "사용자가 명시된 코퍼스의 전송 및 최대 2회 분석/검토 승인"
research-knowledge synthesis-generate PC-... --request R-... --local-app-data "C:\Users\USER\ResearchAgent" --credential-source environment
research-knowledge synthesis-review PS-... --request R-... --local-app-data "C:\Users\USER\ResearchAgent" --credential-source environment
```

실제 네 편의 papers.json과 context.json은 output/multi-paper-20261030에 있습니다. scripts/run_multi_paper_validation.py는 기본 실행에서 미리보기만 반환합니다.

[원문 읽기와 구현 점검 결과](../output/multi-paper-20261030/report.ko.md)

기본 흐름은 [필요 기반 논문 지식 저장소](need_driven_literature.md)입니다. 여러 논문 종합은 현재 질문에 필요할 때 선택하며 발견한 논문 전체를 일괄 읽는 경로로 사용하지 않습니다.
