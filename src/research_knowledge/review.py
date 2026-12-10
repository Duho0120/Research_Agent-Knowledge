"""Explicit human evidence review gate, distinct from permission to read a PDF."""
from __future__ import annotations
import json
import re
from .store import now, uid


def claim_risks(text,quote):
    flags=[]
    if re.search(r"guarantee|every dataset|all datasets|universally|always|모든\s*(?:데이터|분야|경우)|항상|보장",text,re.I):
        flags.append("universal_or_guaranteed_claim_requires_review")
    numbers=set(re.findall(r"\d+(?:\.\d+)?%?",text))
    if numbers-set(re.findall(r"\d+(?:\.\d+)?%?",quote)):
        flags.append("claim_numbers_not_in_quote")
    return flags


def review_analysis(store,analysis_id,*,claim_ids,hypothesis_ids,approve,note,source_checked=False):
    if not note.strip() or not source_checked:
        raise ValueError("A source-check confirmation and human review rationale are required")
    if not claim_ids and not hypothesis_ids:
        raise ValueError("Select specific claim or hypothesis IDs")
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row=db.execute("SELECT payload FROM records WHERE kind='analysis' AND id=?",(analysis_id,)).fetchone()
        if row is None:
            raise ValueError("Unknown analysis")
        analysis=json.loads(row[0])
        claims={c["id"]:c for c in analysis["claims"]}
        if not set(claim_ids).issubset(claims) or not set(hypothesis_ids).issubset(analysis["hypotheses"]):
            raise ValueError("Review IDs are outside this analysis")
        review={"id":uid("V"),"analysis_id":analysis_id,"claim_ids":claim_ids,"hypothesis_ids":hypothesis_ids,
                "decision":"approved" if approve else "rejected","note":note,"source_checked":True,
                "reviewer":"trusted_local_user","created_at":now()}
        for cid in claim_ids:
            claims[cid].update(review_status=review["decision"],review_id=review["id"],
                               interpretation_status="user_reviewed_not_independently_validated")
        for hid in analysis["hypotheses"]:
            hrow=db.execute("SELECT payload FROM records WHERE kind='hypothesis' AND id=?",(hid,)).fetchone()
            h=json.loads(hrow[0])
            if hid in hypothesis_ids:
                h["review_status"]=review["decision"]
                h["review_id"]=review["id"]
            support=[claims[c] for c in h["claim_ids"]]
            rejected=any(c["review_status"]=="rejected" for c in support) or h.get("review_status")=="rejected"
            h["planning_eligible"] = bool(support and all(c["review_status"]=="approved" for c in support) and h.get("review_status")=="approved" and not rejected)
            h["evidence_review_status"]="rejected" if rejected else ("user_reviewed" if h["planning_eligible"] else "pending_evidence_review")
            if not h.get("result_ids"):
                h["status"]="untested" if h["planning_eligible"] else h["evidence_review_status"]
            store.put_in(db,"hypothesis",h)
        analysis["interpretation_status"]="user_reviewed" if claims and all(c["review_status"]=="approved" for c in claims.values()) else "pending_or_rejected"
        analysis.setdefault("review_ids",[]).append(review["id"])
        store.put_in(db,"analysis",analysis)
        store.put_in(db,"review",review)
    return review


def planning_hypotheses(store):
    # Consumers MUST use this gate instead of taking all model output as a plan.
    from .source_policy import eligibility
    return [h for h in store.all("hypothesis") if h.get("planning_eligible") is True
            and h.get("evidence_review_status")=="user_reviewed" and eligibility(store,h['paper_id'])['eligible']]
