"""Transparent offline terminology expansion and evidence-role ranking.
This is a finite bilingual glossary, NOT general translation or semantic search.
"""
from __future__ import annotations
import json
import re
from pathlib import Path

VERSION = "retrieval-v2"
STOP = {"the","a","an","is","are","of","in","to","for","and","or","what","which","how","does","do","this","that","paper","please","tell","me","about","under","our","with","from","proposed"}


def terms(text):
    words = re.findall(r"[a-zA-Z][a-zA-Z0-9]+", text.lower())
    return {w[:-1] if w.endswith('s') and len(w)>4 and not w.endswith('ss') else w for w in words}


def expand_query(query):
    concepts = json.loads(Path(__file__).with_name("glossary.json").read_text(encoding="utf-8"))
    compact = re.sub(r"[\W_]", "", query.lower())
    found=[]
    for c in concepts:
        if any(re.sub(r"[\W_]","",x.lower()) in compact for x in c["aliases"]):
            found.append(c)
    original = terms(query)-STOP
    expanded = set(original)
    for c in found:
        for phrase in c["english"]:
            expanded.update(terms(phrase))
    return {"original_query":query,"terms":sorted(expanded),
            "concepts":found,"method":"offline_bilingual_glossary_plus_lexical",
            "unsupported_korean_only":bool(re.search(r"[가-힣]",query) and not original and not found)}


def matches_concept(e, concept):
    tokens=terms(e["text"])
    return any(terms(phrase).issubset(tokens) for phrase in concept["english"])


def rank_candidates(candidates, expansion, *, include_low_priority=False):
    specific=[c for c in expansion["concepts"] if c.get("specific",False)]
    query_terms=set(expansion["terms"])
    explicit_refs=any(c["id"]=="references" for c in expansion["concepts"])
    role_weight={"body":1.,"passage":1.,"text":1.,"table":.8,"figure":.8,"caption":.7,
                 "equation_candidate":.6,"ocr_supplement":.5,"reference":.07,"author_note":.02,
                 "heading":.04,"fragment":.03,"diagram_label":.03,"footnote":.08,"page_number":0.}
    ranked=[]
    for item in candidates:
        role=item.get("role",item["kind"])
        if not include_low_priority and not explicit_refs and role in {"reference","author_note","heading","fragment","diagram_label","footnote","page_number"}:
            continue
        if specific and not any(matches_concept(item,c) for c in specific):
            continue
        overlap=len(query_terms & terms(item["text"])) / max(1,len(query_terms))
        concept_hits=sum(matches_concept(item,c) for c in expansion["concepts"])
        weight=1. if explicit_refs and role=="reference" else role_weight.get(role,.5)
        result_intent=any(c["id"]=="results" for c in expansion["concepts"])
        result_section=bool(re.search(r"results|translation|variations|parsing",item.get("section",""),re.I))
        intent_boost=1.6 if result_intent and result_section else 1.
        score=intent_boost*weight*(2*overlap+1.5*concept_hits+min(.8,max(0,-item.get("bm25",0))*.025))
        if score<=0:
            continue
        ranked.append(dict(item,search_score=round(score,6),retrieval={"version":VERSION,
                           "method":expansion["method"],"expanded_terms":expansion["terms"],
                           "concept_ids":[c["id"] for c in expansion["concepts"]],"role":role}))
    ranked.sort(key=lambda x:(-x["search_score"], x["id"]))
    result=[]
    seen=set()
    for item in ranked:
        normalized=" ".join(item["text"].split())
        # Suppress duplicate equation/text views when the same source text is present.
        if normalized in seen:
            continue
        if item["kind"]=="equation_candidate" and any(x["page"]==item["page"] and normalized in " ".join(x["text"].split()) for x in result):
            continue
        seen.add(normalized)
        result.append(item)
    return result
