"""Deterministic source-preserving passages; no OCR or model calls."""
from __future__ import annotations
import re
from collections import Counter

VERSION = "passages-v2"
KNOWN = re.compile(r"^(?:\d{1,2}(?:\.\d{1,2})*[.)]?\s*)?(abstract|introduction|background|related work|methods?|experiments?|results?|discussion|conclusions?|limitations|references|bibliography|training|model architecture|optimization|regularization|positional encoding|attention|encoder and decoder stacks)\s*:?$", re.I)
NUMBERED = re.compile(r"^(\d{1,2}(?:\.\d{1,2})*)\s+([A-Z][A-Za-z0-9 ,:/()\-]{2,75})$")


def heading(text):
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    if len(lines) == 2 and re.fullmatch(r"\d{1,2}(?:\.\d{1,2})*", lines[0]):
        lines = [" ".join(lines)]
    if len(lines) != 1:
        return None
    line = lines[0]
    m = KNOWN.fullmatch(line)
    if m:
        return m.group(1).lower()
    m = NUMBERED.fullmatch(line)
    if m and not line.endswith((".",",",";")) and len(m.group(2).split()) <= 9:
        return m.group(2).lower()
    return None


def classify(e, paper=None):
    text = " ".join(e["text"].split())
    if e["kind"] != "text":
        return e["kind"]
    if heading(e["text"]):
        return "heading"
    if re.fullmatch(r"\d+", text):
        return "page_number" if e["bbox"][1] > 700 else "fragment"
    if re.match(r"^(?:figure|fig\.|table)\s*\d+", text, re.I):
        return "caption"
    if e.get("section", "").lower() in {"references", "bibliography"} or re.match(r"^\[\d+\]", text):
        return "reference"
    words = re.findall(r"[A-Za-z][A-Za-z-]*", text)
    if len(text) < 110 and words and sum(w[0].isupper() for w in words)/len(words) >= .8 and not re.search(r"[.!?]$", text):
        return "diagram_label"
    if re.search(r"equal contribution|listing order is random|corresponding author|work performed while|work done while", text, re.I):
        return "author_note"
    # Small fragments inside a detected table are not standalone prose.
    if len(text) < 80 and (not re.search(r"[A-Za-z]{3,}", text) or len(text.split()) < 4):
        return "fragment"
    if e["bbox"][1] > 715 and len(text) < 180:
        return "footnote"
    return "body"


def build_passages(paper, evidence):
    raw = [e for e in evidence if e["kind"] != "passage"]
    texts = sorted((e for e in raw if e["kind"] == "text"), key=lambda e:(e["page"], e["id"]))
    sections, current = [], "unclassified"
    for e in texts:
        title = heading(e["text"])
        if title:
            current = title
            sections.append({"title": " ".join(e["text"].split()), "page":e["page"], "bbox":e["bbox"]})
        e["section"] = current
        e["role"] = classify(e, paper)
    # Propagate corrected section to nontext evidence at the same page/position.
    for e in raw:
        if e["kind"] != "text":
            preceding = [t for t in texts if (t["page"],t["bbox"][1]) <= (e["page"],e["bbox"][1])]
            e["section"] = preceding[-1]["section"] if preceding else "unclassified"
            e["role"] = e["kind"]
    passages, group = [], []
    def flush():
        if not group:
            return
        ids = [x["id"] for x in group]
        from .store import digest
        identity = digest((VERSION+"|"+"|".join(ids)).encode())[:16]
        boxes = [x["bbox"] for x in group]
        p = {"id":"B-"+identity,"kind":"passage","paper_id":paper["id"],"page":group[0]["page"],
             "bbox":[min(b[0] for b in boxes),min(b[1] for b in boxes),max(b[2] for b in boxes),max(b[3] for b in boxes)],
             "section":group[0]["section"],"role":group[0]["role"],
             "text":"\n".join(x["text"] for x in group),"asset":None,
             "method":"source_block_grouping","quality":"reading_order_unverified","bundle_version":VERSION,
             "source_spans":[{"evidence_id":x["id"],"page":x["page"],"bbox":x["bbox"],"start":0,"end":len(x["text"])} for x in group]}
        if p["role"]=="body" and len(" ".join(p["text"].split()))<35:
            p["role"]="fragment"
        passages.append(p)
        group.clear()
    for e in texts:
        # Never cross page, section, role or column. Preserve every source block,
        # including fragments, but demote them later in retrieval.
        if group:
            prev = group[-1]
            width = next((p["width"] for p in paper.get("pages",[]) if p["page"]==e["page"]),600)
            def col(x):
                b=x["bbox"]
                return "right" if b[0] > width*.48 else ("left" if b[2] < width*.54 else "full")
            gap = e["bbox"][1]-prev["bbox"][3]
            if (e["page"]!=prev["page"] or e["section"]!=prev["section"] or e["role"]!=prev["role"]
                or col(e)!=col(prev) or gap>24 or gap < -8
                or sum(len(x["text"]) for x in group)+len(e["text"])>1800):
                flush()
        group.append(e)
    flush()
    # Verify exact source-span coverage (separators in passage text are derived).
    source_chars = sum(len(e["text"]) for e in texts)
    span_chars = sum(s["end"]-s["start"] for b in passages for s in b["source_spans"])
    if source_chars != span_chars:
        raise ValueError("Passage grouping lost source characters")
    paper["sections"] = sections
    paper["passage_stats"] = {"version":VERSION,"raw_blocks":len(texts),"passages":len(passages),
                              "source_chars":source_chars,"covered_source_chars":span_chars,
                              "roles":dict(Counter(x["role"] for x in passages))}
    return paper,raw+passages


def prepare_paper(store,paper_id):
    paper=store.get("paper",paper_id)
    items=[e for e in store.all("evidence") if e["paper_id"]==paper_id]
    paper,items=build_passages(paper,items)
    store.save_paper(paper,items)
    from .store import dump
    folder=store.root/"extracted"/paper_id
    if folder.is_dir():
        (folder/"manifest.json").write_text(dump(paper),encoding="utf-8")
    return paper["passage_stats"]
