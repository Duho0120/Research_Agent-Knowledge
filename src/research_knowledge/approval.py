"""Trusted user actions are CLI commands; agent-origin requests never self-approve."""
from __future__ import annotations
import json
from .store import now, uid


class ApprovalRequired(PermissionError):
    pass


def create_request(store, *, origin, operation, question, reason, paper_sha=None,
                   intent=None, external=False, model=None, max_calls=3, max_images=2, source_manifest=None):
    if origin not in {"user", "agent"} or operation not in {"analyze", "search", "synthesize", "consult"}:
        raise ValueError("Invalid request origin or operation")
    if not question.strip() or not reason.strip():
        raise ValueError("A research question and reason are required")
    if operation == "analyze" and not paper_sha:
        raise ValueError("Analysis scope must bind to a PDF SHA256")
    if external and not model:
        raise ValueError("Choose a model for external processing")
    if max_calls < 1 or max_calls > 20 or max_images < 0 or max_images > 10:
        raise ValueError("Invalid call/image budget")
    if origin == "user" and not (intent or "").strip():
        raise ValueError("Explicit user instruction is required")
    if operation == "synthesize":
        if paper_sha is not None or not isinstance(source_manifest,dict) or not source_manifest.get('corpus_id') or not source_manifest.get('manifest_sha256') or not 2<=len(source_manifest.get('papers',[]))<=5:
            raise ValueError('Multi-paper synthesis requires an explicit source manifest, not a fake PDF hash')
    if operation == "consult":
        if (paper_sha is not None or not isinstance(source_manifest,dict)
                or source_manifest.get('packet_kind') not in {'workflow_change_packet','need_packet','transfer_packet','experiment_plan_packet','experiment_plan_review_packet','wiki_packet','search_query_packet','search_screen_packet','reading_context_packet'}
                or not source_manifest.get('packet_id') or not source_manifest.get('packet_sha256')
                or max_calls != 1 or max_images != 0):
            raise ValueError('Consultation requires one exact question packet, one call and zero images')
    record = {
        "id": uid("R"), "origin": origin, "operation": operation,
        "question": question, "reason": reason,
        "scope": {"paper_sha256": paper_sha, "max_papers": 1,
                  "max_calls": max_calls, "max_images": max_images,
                  "external_processing": bool(external), "model": model},
        "status": "approved" if origin == "user" else "pending",
        "decision_by": "user_instruction" if origin == "user" else None,
        "user_instruction": intent if origin == "user" else None,
        "created_at": now(), "usage": {"calls": 0, "images": 0},
    }
    if operation in {"synthesize", "consult"}:
        from copy import deepcopy
        record['scope']['source_manifest']=deepcopy(source_manifest)
        record['scope']['max_papers']=len(source_manifest['papers']) if operation=='synthesize' else len(source_manifest.get('paper_ids',[]))
    return store.put("request", record)


def decide(store, request_id, *, approve, note):
    if not note.strip():
        raise ValueError("User decision note is required")
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT payload FROM records WHERE kind='request' AND id=?", (request_id,)).fetchone()
        if row is None:
            raise ValueError("Unknown request")
        req = json.loads(row[0])
        if req["status"] != "pending":
            raise ValueError("Only a pending request can be decided; create a new request to change scope")
        req.update(status="approved" if approve else "denied", decision_by="user_review",
                   decision_note=note, decided_at=now())
        store.put_in(db, "request", req)
    return req


def authorize(store, request_id, *, operation, paper_sha=None, external=False):
    req = store.get("request", request_id)
    if req["status"] != "approved":
        raise ApprovalRequired(f"Research request {request_id} is {req['status']}; user approval required")
    if req["operation"] != operation:
        raise ApprovalRequired("Operation is outside the approved scope")
    if paper_sha is not None and req["scope"]["paper_sha256"] != paper_sha:
        raise ApprovalRequired("PDF is outside the approved scope")
    if external and not req["scope"]["external_processing"]:
        raise ApprovalRequired("External model processing was not approved")
    return req


def reserve_call(store, request_id, *, paper_sha, images=0, call_record=None, operation="analyze"):
    # Atomic reservation happens BEFORE provider invocation. Failed calls count;
    # SDK retries are disabled so the request budget remains meaningful.
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT payload FROM records WHERE kind='request' AND id=?", (request_id,)).fetchone()
        if row is None:
            raise ApprovalRequired("Unknown request")
        req = json.loads(row[0])
        scope, usage = req["scope"], req["usage"]
        if req["status"] != "approved" or req["operation"] != operation or operation not in {"analyze","search","synthesize","consult"} or not scope["external_processing"] or scope["paper_sha256"] != paper_sha:
            raise ApprovalRequired("External processing is not approved for this PDF")
        if usage["calls"] >= scope["max_calls"] or usage["images"] + images > scope["max_images"]:
            raise ApprovalRequired("Approved call/image budget exhausted; request user approval for more")
        usage["calls"] += 1
        if call_record is not None:
            call_record["attempt"] = usage["calls"]
            store.put_in(db, "usage", call_record)
        usage["images"] += images
        store.put_in(db, "request", req)
    return req
