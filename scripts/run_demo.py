"""Offline end-to-end demo. No API keys, no external search, no simulated model conclusions."""
import argparse
import json
from pathlib import Path
from research_knowledge.approval import ApprovalRequired, create_request
from research_knowledge.analysis import analyze
from research_knowledge.extraction import extract_pdf
from research_knowledge.store import Store, digest, dump
from research_knowledge.wiki import export_wiki


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pdf",required=True)
    p.add_argument("--context",default="examples/experiment_context.json")
    p.add_argument("--intent",required=True,help="Actual user's authorization to test this attachment")
    p.add_argument("--data",default="data/demo")
    p.add_argument("--vault",default="vault")
    p.add_argument("--report",default="output/demo-report.md")
    args=p.parse_args()
    store=Store(args.data)
    context=json.loads(Path(args.context).read_text(encoding="utf-8-sig"))
    sha=digest(Path(args.pdf).read_bytes())
    pending=create_request(store,origin="agent",operation="analyze",question=context["question"],reason="DEMO: agent judges additional paper evidence is needed",paper_sha=sha)
    blocked=False
    try:
        extract_pdf(store,args.pdf,pending["id"])
    except ApprovalRequired:
        blocked=True
    assert blocked, "Pending requests must never execute"
    user=create_request(store,origin="user",operation="analyze",question=context["question"],reason=context.get("feedback") or "User attachment",paper_sha=sha,intent=args.intent)
    paper=extract_pdf(store,args.pdf,user["id"])
    analysis=analyze(store,paper["id"],user["id"],context)
    selected=store.search("experimental results baseline accuracy limitations",limit=5,paper_id=paper["id"])
    wiki=export_wiki(store,args.vault)
    # Restart the DB facade, then check persistent evidence and index rebuilding.
    reopened=Store(args.data)
    restart_ok=reopened.get("paper",paper["id"])["sha256"]==sha
    index=reopened.rebuild_index()
    text_evidence=[e for e in reopened.all("evidence") if e["paper_id"]==paper["id"] and e["kind"]=="text"]
    figures=[e for e in reopened.all("evidence") if e["paper_id"]==paper["id"] and e["kind"]=="figure"]
    tables=[e for e in reopened.all("evidence") if e["paper_id"]==paper["id"] and e["kind"]=="table"]
    summary={"paper_id":paper["id"],"pages":paper["page_count"],"extracted_text_chars":paper["total_text_chars"],
             "indexed_text_chars":paper["indexed_text_chars"],"extracted_text_coverage_percent":round(paper["indexed_text_chars"] / max(1,paper["total_text_chars"])*100,2),
             "evidence_counts":paper["evidence_counts"],"ocr_statuses":{s:sum(x["ocr_status"]==s for x in paper["pages"]) for s in sorted({x["ocr_status"] for x in paper["pages"]})},
             "pending_request_blocked":blocked,"pending_request_id":pending["id"],"restart_ok":restart_ok,
             "analysis_status":analysis["status"],"real_llm_or_vision_calls":0,"index":index,
             "wiki":wiki,"tail_page_searchable":bool(text_evidence and reopened.search(text_evidence[-1]["text"].split()[0],paper_id=paper["id"]))}
    report=Path(args.report);report.parent.mkdir(parents=True,exist_ok=True)
    lines=["# 논문 지식 서비스 — 실제 PDF 오프라인 실행 결과","",
           "이 결과는 실제 원문 추출·저장·검색·위키 생성 결과입니다. LLM/Vision을 호출하지 않았으며 가설이나 성능 향상을 만들어내지 않았습니다.","",
           "## 실행 지표","","```json",dump(summary),"```","",
           "전체 추출 텍스트 인덱싱 비율은 OCR 성공률이나 논문 이해 정확도를 뜻하지 않습니다.","",
           "## 승인 흐름","",f"- 에이전트 요청 {pending['id']}: pending 유지, 추출 실행 차단 확인.",
           f"- 별도 사용자 직접 첨부 요청 {user['id']}: 해당 PDF 추출 진행. 승인 질문 반복 없음.","",
           "## 원문과 지식 연결","",f"- [옵시디언 시작 문서]({(Path(args.vault).resolve()/'README.md').as_posix()})",
           f"- [논문 카드]({(Path(args.vault).resolve()/'papers'/(paper['id']+'.md')).as_posix()})",
           f"- [원본 PDF]({(store.root/paper['original']).as_posix()})","","## 검색된 원문 근거 예시",""]
    for e in selected:
        target=(Path(args.vault).resolve()/"evidence"/(e["id"]+".md")).as_posix()
        lines += [f"- [{e['id']}]({target}) — {e['kind']}, p.{e['page']}","","> "+" ".join(e["text"][:550].split()),""]
    lines += ["## 추출한 이미지 예시",""]
    for e in (tables[:1]+figures[:1]):
        lines += [f"{e['kind']} — p.{e['page']}, 상태: {e['quality']}","",f"![원문 영역]({(store.root/e['asset']).as_posix()})",""]
    lines += ["## 경고와 미검증 사항",""]+[f"- {w}" for w in paper["warnings"]]
    lines += ["- 실제 OCR 엔진 정확도, 실제 LLM/Vision 출력 품질, 기존 실험 루프 연결은 이번 실행에서 검증하지 않았습니다.",
              "- 자동 논문 검색/다운로드 및 기존 사용자 피드백 화면 연동은 후속 범위입니다."]
    report.write_text("\n".join(lines)+"\n",encoding="utf-8")
    report.with_suffix(".json").write_text(dump(summary),encoding="utf-8")
    print(dump(summary))
    print("report:",str(report.resolve()))


if __name__=="__main__":
    main()
