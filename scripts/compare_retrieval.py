"""Read-only baseline comparison on a copied local knowledge store. No API calls."""
from __future__ import annotations
import argparse
import json
import re
import shutil
import sqlite3
from pathlib import Path
from collections import Counter
from research_knowledge.store import Store, dump, digest
from research_knowledge.passages import prepare_paper
from research_knowledge.retrieval import expand_query
from research_knowledge.wiki import export_wiki

CASES=[
    {"id":"ko_smoothing","query":"라벨 스무딩이 정확도에 미치는 영향은?","pages":[8],"terms":["label smoothing"]},
    {"id":"en_smoothing","query":"label smoothing accuracy","pages":[8],"terms":["label smoothing"]},
    {"id":"ko_schedule","query":"학습률과 워밍업 설정은 어떻게 했나?","pages":[7],"terms":["warmup"]},
    {"id":"ko_position","query":"위치 인코딩은 어떤 방식을 썼나?","pages":[6],"terms":["positional","sinusoid"]},
    {"id":"ko_heads_results","query":"멀티헤드 어텐션의 헤드 수에 따른 성능 비교","pages":[9],"terms":["heads"]},
    {"id":"ko_source_code","query":"코드 공개 위치와 구현체는?","pages":[10],"terms":["github"]},
    {"id":"ko_paraphrase","query":"라벨평활화가 번역 품질에 어떤 영향을 줬는가?","pages":[8],"terms":["label smoothing"]},
    {"id":"unsupported","query":"알려지지않은새로운전문용어","pages":[],"terms":[]},
]


def old_search(db, query, limit=3):
    tokens=list(dict.fromkeys(re.findall(r"[^\W_]+",query)))[:40]
    expression=" OR ".join('"'+t.replace('"','""')+'"' for t in tokens)
    if not expression:return []
    rows=db.execute("SELECT id FROM evidence_fts WHERE evidence_fts MATCH ? ORDER BY bm25(evidence_fts) LIMIT ?",(expression,limit)).fetchall()
    return [json.loads(db.execute("SELECT payload FROM records WHERE kind='evidence' AND id=?",(r[0],)).fetchone()[0]) for r in rows]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline",default="data/verified-demo")
    p.add_argument("--data",default="data/retrieval-v2")
    p.add_argument("--vault",default="vault-retrieval-v2")
    p.add_argument("--report",default="output/retrieval-comparison.md")
    args=p.parse_args()
    baseline=Path(args.baseline).resolve();target=Path(args.data).resolve()
    if target==baseline:raise ValueError("Baseline must stay untouched")
    if not target.exists():shutil.copytree(baseline,target)
    baseline_hash=digest((baseline/"knowledge.sqlite3").read_bytes())
    db=sqlite3.connect((baseline/"knowledge.sqlite3").as_uri()+"?mode=ro",uri=True)
    store=Store(target);paper=store.all("paper")[0];pid=paper["id"]
    if pid != "P-bdfaa68d8984f0dc02be":
        raise ValueError("These development cases target the original reference PDF; define new cases for other papers")
    old_text=[json.loads(r[0]) for r in db.execute("SELECT payload FROM records WHERE kind='evidence'") if json.loads(r[0])["kind"]=="text"]
    stats=prepare_paper(store,pid)
    index=store.rebuild_index()
    cases=[]
    def brief(h):
        return {"id":h["id"],"page":h["page"],"kind":h["kind"],"role":h.get("role"),"text":h["text"][:1400]}
    for case in CASES:
        before=old_search(db,case["query"])
        after=store.search(case["query"],limit=3,paper_id=pid)
        def hit(rows):
            return any(h["page"] in case["pages"] and any(t in " ".join(h["text"].lower().split()) for t in case["terms"]) for h in rows)
        cases.append(dict(case,before=[brief(x) for x in before],after=[brief(x) for x in after],
                          before_hit_at_3=hit(before) if case["pages"] else None,
                          after_hit_at_3=hit(after) if case["pages"] else None,
                          query_plan=expand_query(case["query"])))
    # Keep historical analysis untouched and add an explicitly offline record
    # under the already approved, identical PDF/question scope.
    history=store.all("analysis")
    if not any(a.get("retrieval_version")=="retrieval-v2" for a in history):
        from research_knowledge.analysis import analyze
        old=next((a for a in history if a["paper_id"]==pid),None)
        if old:
            analyze(store,pid,old["request_id"],old["context"],use_external=False)
    wiki=export_wiki(store,args.vault)
    body=[e for e in store.all("evidence") if e["kind"]=="passage" and e.get("role")=="body" and not e.get("superseded")]
    positive=[c for c in cases if c["pages"]]
    summary={"baseline_unchanged":baseline_hash==digest((baseline/"knowledge.sqlite3").read_bytes()),"paper_id":pid,"before_raw_text_blocks":len(old_text),
             "before_short_blocks_under_35":sum(len(" ".join(e["text"].split()))<35 for e in old_text),
             "after_primary_body_passages":len(body),"after_short_body_passages_under_35":sum(len(" ".join(e["text"].split()))<35 for e in body),
             "source_chars":stats["source_chars"],"covered_source_chars":stats["covered_source_chars"],
             "positive_cases":len(positive),"before_hit_at_3":sum(c["before_hit_at_3"] for c in positive),
             "after_hit_at_3":sum(c["after_hit_at_3"] for c in positive),
             "unsupported_query_abstained":not cases[-1]["after"],
             "false_section_removed":not any(s["title"]=="results to the base model." for s in store.get("paper",pid)["sections"]),
             "real_external_calls":0,"wiki":wiki,"index":index}
    report=Path(args.report);report.parent.mkdir(parents=True,exist_ok=True)
    report.with_suffix('.json').write_text(dump({"summary":summary,"cases":cases}),encoding='utf-8')
    lines=["# 근거 묶음·한국어 검색 개선 비교","","같은 PDF와 같은 질문을 사용했습니다. 이전 저장소는 읽기 전용이며 개선 결과는 사본에 저장했습니다.","",
           "이 평가는 한 논문과 개발용 질문 7개, 지원하지 않는 질문 1개입니다. 범용 번역·의미 검색 또는 실제 LLM 분석의 성능 평가가 아닙니다.","",
           "## 결과 요약","","```json",dump(summary),"```","","Hit@3는 지정 페이지와 관련 표현이 상위 3개 중 하나에 포함됐는지 확인한 값이며 답변 정확도/주장 지지 판정이 아닙니다.","",
           "## 동일 질문 비교","","|질문|이전 관련 근거@3|개선 관련 근거@3|개선 상위 페이지|","|---|---|---|---|"]
    for c in cases:
        lines.append(f"|{c['query']}|{c['before_hit_at_3']}|{c['after_hit_at_3']}|{', '.join(str(h['page']) for h in c['after']) or '없음'}|")
    lines += ["","## 검색 근거 예시",""]
    for c in cases:
        lines += [f"### {c['query']}","",f"용어 확장: {', '.join(c['query_plan']['terms']) or '지원 용어 없음'}",""]
        for h in c["after"][:1]:
            target=(Path(args.vault).resolve()/"evidence"/(h["id"]+".md")).as_posix()
            lines += [f"[근거 {h['id']}]({target}) — p.{h['page']}","","> "+" ".join(h['text'][:1000].split()),""]
    lines += ["## 해석 검토 경계","","원문 인용 존재와 주장 해석의 타당성은 구분합니다. 모델 출력은 pending_evidence_review이며 계획에 자동 반영되지 않습니다. 신뢰된 로컬 사용자가 출처 지지와 가설 적용을 각각 검토한 경우에만 ready에 나타납니다. 이 CLI 경계는 인증된 사용자 피드백 UI를 대체하지 않습니다.","",
              "## 남은 한계","","- 한국어 지원은 공개된 로컬 용어 사전 범위입니다. 일반 번역/임베딩 의미 검색은 미구현입니다.",
              "- 문단 묶음·역할·읽기 순서는 휴리스틱이며 완벽한 레이아웃 복원이 아닙니다.",
              "- 자동 의미 검증은 하지 않습니다. 위험 표현을 표시하고 미검증 결과의 계획 반영을 차단합니다.",
              "- 실제 OCR/LLM/Vision 호출과 연구에이전트 연결은 이번 검증에 포함하지 않았습니다."]
    report.write_text("\n".join(lines)+"\n",encoding='utf-8')
    print(dump(summary))
    for c in cases:print(c['id'],c['before_hit_at_3'],c['after_hit_at_3'],[h['page'] for h in c['after']])


if __name__=='__main__':main()
