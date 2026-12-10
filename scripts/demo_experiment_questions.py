"""Local stage-1 examples only; all input scenarios are synthetic."""
import argparse
import json
from pathlib import Path
from research_knowledge.store import Store, dump
from research_knowledge.questioning import prepare_questions, questions_markdown


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="output/questioning-stage1-20261031")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    out = Path(args.output).resolve()
    out.mkdir(parents=True, exist_ok=True)
    if (out / "demo.json").exists():
        raise SystemExit("Demo already exists; choose a fresh output directory")
    store = Store(out / "store")
    results = []
    for name in ("bike", "vision", "rag", "materials", "hypothesis", "no-gap"):
        s = json.loads((root / "examples" / "questioning" / (name + ".json")).read_text(encoding="utf-8"))
        r = prepare_questions(store, s)
        results.append(r)
        (out / (name + ".md")).write_text(questions_markdown(r), encoding="utf-8")
    (out / "demo.json").write_text(dump(results), encoding="utf-8")
    lines = ["# 실험별 질문 정리 — 1단계 검토 자료", "",
             "모든 사례는 설계 검토용 가상 입력입니다. 기존 Bike 실험 로그를 읽거나 실제 성과를 재분석한 결과가 아닙니다.", "",
             "구조화된 목표·관찰·불확실성을 질문으로 정리했습니다. 자유 로그의 자동 이해·불확실성 자동 발견·LLM 품질 검증은 아직 하지 않았습니다.", "",
             "## 서로 다른 실험의 질문", ""]
    for r in results[:4]:
        s = r["snapshot"]
        lines += ["### " + s["experiment_id"], "", "관찰: " + s["observations"][0]["statement"],
                  "기존 개선축: " + s["current_axis"], "", r["questions"][0]["question"], ""]
    lines += ["## 같은 실험 안에서도 질문의 성격을 구분", ""]
    for q in results[0]["questions"]:
        lines += ["- " + q["kind"] + ": " + q["unknown"] + " / " + q["route_hint"]]
    lines += ["", "가정 사례는 conditional_unverified, 불확실성이 없는 사례는 질문 0개로 기록했습니다.", "",
              "## 확인 범위", "",
              "추가 검색·논문 읽기·아이디어 평가·다음 회차 재사용은 실행하지 않았습니다. 기존 개선축 변경도 미결정입니다.",
              "모델/API 호출 0회. 원래 에이전트 연결·학습·제출 없음. 별도 저장소의 가상 사례만 사용했습니다.", "",
              "집중 테스트 20개 및 전체 테스트 결과는 focused-tests.xml과 all-tests.xml을 확인하세요.", "",
              "## 판단을 부탁드리는 부분", "",
              "질문이 너무 넓은지, 현재 결정에 필요한 정보가 드러나는지, 관찰·가정·직접 실험해야 할 사항의 구분이 적절한지 검토해 주세요.",
              "실제 로그로부터 질문을 자동 발견하는 수준을 원한다면 현재 규칙 기반 초안 생성 다음에 그 기능을 별도로 구현해야 합니다.", ""]
    (out / "report.ko.md").write_text("\n".join(lines), encoding="utf-8")
    print(dump({"scenarios": len(results), "questions": sum(len(r["questions"]) for r in results), "provider_calls": 0, "report": str(out / "report.ko.md")}))


if __name__ == "__main__":
    main()
