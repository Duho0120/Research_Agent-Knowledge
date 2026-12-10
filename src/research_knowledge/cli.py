from __future__ import annotations
import argparse
import json
import os
import sys
from pathlib import Path
from contextlib import nullcontext
from .approval import create_request, decide
from .analysis import analyze, add_user_hypothesis, record_result
from .extraction import extract_pdf
from .store import Store, digest, dump
from .wiki import export_wiki
from .telemetry import measured_stage, usage_report, report_markdown


def context_file(path):
    from .analysis import validate_context
    return validate_context(json.loads(Path(path).read_text(encoding="utf-8-sig")))


def compact(paper):
    return {k:v for k,v in paper.items() if k not in {"pages","sections"}}


def main(argv=None):
    # Windows console defaults (cp949) cannot encode paper symbols/Greek text.
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            reconfigure(encoding="utf-8")
    parser=argparse.ArgumentParser(description="Independent paper knowledge; no research without user authority")
    parser.add_argument("--data",default="data",help="Local private data directory")
    sub=parser.add_subparsers(dest="command",required=True)
    p=sub.add_parser("attach",help="Trusted user attaches a PDF and requests analysis")
    p.add_argument("pdf");p.add_argument("--context",required=True);p.add_argument("--intent",required=True)
    p.add_argument("--external",action="store_true");p.add_argument("--model");p.add_argument("--local-app-data");p.add_argument("--coverage",choices=["focused","full_text"],default="focused");p.add_argument("--visual-evidence",nargs="*");p.add_argument("--credential-source",choices=["saved","environment"],default="saved")
    p.add_argument("--language",default="eng");p.add_argument("--max-calls",type=int,default=3);p.add_argument("--max-images",type=int,default=2)
    p=sub.add_parser("request",help="Record a research request; agent requests always await approval")
    p.add_argument("--origin",choices=["agent","user"],default="agent")
    p.add_argument("--operation",choices=["analyze","search"],default="analyze")
    p.add_argument("--pdf");p.add_argument("--question",required=True);p.add_argument("--reason",required=True)
    p.add_argument("--intent");p.add_argument("--external",action="store_true");p.add_argument("--model")
    p.add_argument("--max-calls",type=int,default=3);p.add_argument("--max-images",type=int,default=2)
    for command in ("approve","deny"):
        p=sub.add_parser(command,help="Trusted user decision; never call autonomously from an agent")
        p.add_argument("request_id");p.add_argument("--note",required=True)
    p=sub.add_parser("ingest");p.add_argument("pdf");p.add_argument("--request",required=True);p.add_argument("--language",default="eng")
    p=sub.add_parser("analyze");p.add_argument("paper_id");p.add_argument("--request",required=True);p.add_argument("--context",required=True);p.add_argument("--external",action="store_true");p.add_argument("--local-app-data");p.add_argument("--coverage",choices=["focused","full_text"],default="focused");p.add_argument("--visual-evidence",nargs="*");p.add_argument("--credential-source",choices=["saved","environment"],default="saved")
    p=sub.add_parser("search",help="Search ALREADY STORED evidence; this is not web search")
    p.add_argument("query");p.add_argument("--paper");p.add_argument("--limit",type=int,default=8)
    p=sub.add_parser("hypothesis",help="Record a user-provided hypothesis, never label it model-generated")
    p.add_argument("paper_id");p.add_argument("--context",required=True);p.add_argument("--title",required=True);p.add_argument("--change",required=True)
    p.add_argument("--evidence",nargs="+",required=True);p.add_argument("--conditions",required=True);p.add_argument("--test",required=True);p.add_argument("--reject-if",required=True)
    p=sub.add_parser("result");p.add_argument("hypothesis_id");p.add_argument("--experiment",required=True)
    p.add_argument("--outcome",choices=["observed_improvement","no_improvement","inconclusive"],required=True)
    p.add_argument("--metrics",required=True,help="JSON file with comparable metrics and conditions");p.add_argument("--note",required=True)
    p=sub.add_parser("export");p.add_argument("--vault",default="vault")
    p=sub.add_parser("list");p.add_argument("kind",choices=["literature_exploration","paper","request","analysis","hypothesis","result","plan","plan_review","usage","stage","discovery","candidate","task","plan_draft","audit_protocol","audit_result","reading_need","grounded_plan","execution_approval","round_context","research_insight","insight_bundle","followup","paper_corpus","paper_synthesis","literature_note","literature_need","reading_intent","experiment_questions","need_packet","need_assessment","targeted_reading","reading_scope_link","reading_receipt","transfer_packet","experiment_learning","learning_result"])
    sub.add_parser("reindex")
    p=sub.add_parser("prepare",help="Build source-linked passages from already stored evidence")
    p.add_argument("paper_id")
    p=sub.add_parser("query-plan",help="Explain offline terminology expansion without a model")
    p.add_argument("query")
    p=sub.add_parser("review",help="Trusted human checks source support; separate from research permission")
    p.add_argument("analysis_id");p.add_argument("--claims",nargs="*",default=[]);p.add_argument("--hypotheses",nargs="*",default=[])
    p.add_argument("--decision",choices=["approve","reject"],required=True)
    p.add_argument("--note",required=True);p.add_argument("--source-checked",action="store_true")
    sub.add_parser("ready",help="Only explicitly reviewed hypotheses eligible for future planning")
    p=sub.add_parser("usage", help="Durable call usage and estimated costs; unknown is not zero")
    p.add_argument("--request");p.add_argument("--paper");p.add_argument("--experiment")
    p.add_argument("--format",choices=["json","markdown"],default="json");p.add_argument("--output")
    p=sub.add_parser("local-app-info", help="Explicit read-only local app configuration; no secret values")
    p.add_argument("--local-app-data",required=True);p.add_argument("--credential-source",choices=["saved","environment"],default="saved")
    p=sub.add_parser("plan", help="Record applicability and axis proposal; never mutate experiment state")
    p.add_argument("hypothesis_id");p.add_argument("--state",required=True);p.add_argument("--assessment",required=True);p.add_argument("--round-context")
    p=sub.add_parser("plan-review", help="Trusted local human review of a specific candidate")
    p.add_argument("plan_id");p.add_argument("--state",required=True);p.add_argument("--decision",choices=["approve","reject"],required=True)
    p.add_argument("--note",required=True);p.add_argument("--direction-change-authorized",action="store_true")
    p=sub.add_parser("plans-ready", help="Recheck source gate and unchanged state before isolated execution")
    p.add_argument("--state",required=True)
    p=sub.add_parser("discover",help="Approved external metadata search; not a full-text review")
    p.add_argument("--request",required=True);p.add_argument("--query",required=True);p.add_argument("--limit",type=int,default=5)
    for name in ("screen","critique"):
        p=sub.add_parser(name,help="Tracked high-cost screening or critical review; no source approval")
        p.add_argument("record_id");p.add_argument("--request",required=True);p.add_argument("--context",required=True)
        p.add_argument("--local-app-data",required=True);p.add_argument("--credential-source",choices=["saved","environment"],default="saved")
    p=sub.add_parser("audit-protocol",help="Bind a Bike-only time-weight audit to an exact completed critique")
    p.add_argument("--analysis",required=True);p.add_argument("--critique",required=True);p.add_argument("--protocol",required=True)
    p=sub.add_parser("audit-run",help="Run the historical Bike-only time-weight comparison on copied data; no submissions")
    p.add_argument("protocol_id");p.add_argument("--train",required=True)
    for parser_name in ("attach","ingest"):
        sub.choices[parser_name].add_argument("--ocr-runtime",help="Explicit isolated Tesseract prefix; no system PATH mutation")
    p=sub.add_parser("discussion-prepare",help="Offline plan input from a reading bundle and explicit observations/options")
    p.add_argument("bundle_id");p.add_argument("--observations",required=True);p.add_argument("--options",required=True);p.add_argument("--reading-context");p.add_argument("--deep-reading");p.add_argument("--axis-scope");p.add_argument("--change-spec");p.add_argument("--readiness");p.add_argument("--proposed-stage",choices=["application","diagnostic"],default="application")
    p.add_argument("--context-review")
    p=sub.add_parser("discussion-review-prepare",help="Freeze an accepted discussion draft for independent review")
    p.add_argument("plan_id")
    p=sub.add_parser("discussion-request",help="One approved paid call for the exact frozen packet; agent origin stays pending")
    p.add_argument("packet_id");p.add_argument("--kind",choices=["experiment_plan_packet","experiment_plan_review_packet"],required=True)
    p.add_argument("--model",required=True);p.add_argument("--origin",choices=["agent","user"],default="agent");p.add_argument("--intent")
    p=sub.add_parser("discussion-run",help="Run one already approved plan/review call, never execute an experiment")
    p.add_argument("packet_id");p.add_argument("--request",required=True);p.add_argument("--local-app-data",required=True)
    p.add_argument("--credential-source",choices=["saved","environment"],default="saved")
    p.add_argument("--max-output-tokens",type=int,default=4000);p.add_argument("--max-input-bytes",type=int,default=60000)
    p=sub.add_parser("discussion-show",help="Inspect draft/review/outcome freshness, no API")
    p.add_argument("record_id");p.add_argument("--kind",choices=["experiment_plan","experiment_plan_review","experiment_plan_outcome"],default="experiment_plan")
    p.add_argument("--format",choices=["json","markdown"],default="markdown");p.add_argument("--output")
    p=sub.add_parser("discussion-archive",help="Bind accepted discussion records to their own project for local reuse")
    p.add_argument("plan_id")
    p=sub.add_parser("discussion-outcome",help="Trusted user reports a scoped result or explicitly records not-run; never training")
    p.add_argument("plan_id");p.add_argument("--report",required=True,help="JSON status/note/metrics/conditions/provenance")
    p=sub.add_parser("wiki-prepare",help="Select explicit sources and current topic revision; no API or all-paper reading")
    p.add_argument("--project",required=True);p.add_argument("--topic",required=True);p.add_argument("--question",required=True)
    p.add_argument("--sources",required=True);p.add_argument("--related",nargs="*",default=[])
    p=sub.add_parser("wiki-request",help="One paid wiki change proposal; agent origin stays pending")
    p.add_argument("packet_id");p.add_argument("--model",required=True);p.add_argument("--origin",choices=["agent","user"],default="agent");p.add_argument("--intent")
    p=sub.add_parser("wiki-generate",help="Generate one source-linked wiki change, without applying it")
    p.add_argument("packet_id");p.add_argument("--request",required=True);p.add_argument("--local-app-data",required=True)
    p.add_argument("--credential-source",choices=["saved","environment"],default="saved")
    p.add_argument("--max-output-tokens",type=int,default=4000);p.add_argument("--max-input-bytes",type=int,default=60000)
    p=sub.add_parser("wiki-propose",help="Validate a caller-authored wiki change; never pretend it was model-generated")
    p.add_argument("packet_id");p.add_argument("--content",required=True)
    p=sub.add_parser("wiki-apply",help="Apply validated change as a new immutable revision; no execution authority")
    p.add_argument("change_id");p.add_argument("--review")
    p=sub.add_parser("wiki-show",help="Read current topic page and source freshness")
    p.add_argument("page_id");p.add_argument("--format",choices=["json","markdown"],default="markdown");p.add_argument("--output")
    p=sub.add_parser("wiki-lint",help="Offline source/revision/link/conflict checks; no semantic LLM claim")
    p.add_argument("--project",required=True)
    p=sub.add_parser("oa-resolve",help="Resolve a supported public repository identifier without downloading")
    p.add_argument("identifier")
    p=sub.add_parser("oa-fetch",help="Download approved public scholarly PDF, never bypass access controls")
    p.add_argument("url");p.add_argument("--request",required=True)
    p=sub.add_parser("semantic-search",help="Explicit paid/cached hybrid embedding search")
    p.add_argument("query");p.add_argument("--project",required=True);p.add_argument("--intent",required=True)
    p.add_argument("--local-app-data",required=True);p.add_argument("--credential-source",choices=["saved","environment"],default="saved")
    p=sub.add_parser("memory-bind",help="Explicitly bind stored knowledge to a project; grants no source approval")
    p.add_argument("kind");p.add_argument("record_id");p.add_argument("--project",required=True)
    p=sub.add_parser("memory-search",help="Search prior project knowledge locally; no external API")
    p.add_argument("query");p.add_argument("--project",required=True);p.add_argument("--limit",type=int,default=8)
    p=sub.add_parser("round-context",help="Prepare source-linked prior knowledge for an isolated next round")
    p.add_argument("--project",required=True);p.add_argument("--round",required=True);p.add_argument("--question",required=True)
    p.add_argument("--constraints",required=True,help="JSON list with current constraints")
    p.add_argument("--output")
    p=sub.add_parser("round-context-check",help="Reject stale or revoked prior context before reuse")
    p.add_argument("context_id")
    p=sub.add_parser("grounded-request",help="Explicit scope for next-round generation and critical review only")
    p.add_argument("--context",required=True);p.add_argument("--analysis",required=True);p.add_argument("--model",required=True)
    p.add_argument("--origin",choices=["agent","user"],default="agent");p.add_argument("--intent")
    p=sub.add_parser("grounded-generate",help="Tracked model-generated plan from retrieved knowledge; never executes")
    p.add_argument("--request",required=True);p.add_argument("--context",required=True);p.add_argument("--analysis",required=True)
    p.add_argument("--state",required=True);p.add_argument("--protocols",required=True)
    p.add_argument("--local-app-data",required=True);p.add_argument("--credential-source",choices=["saved","environment"],default="saved")
    p=sub.add_parser("grounded-review",help="Critically review a generated draft; not execution permission")
    p.add_argument("plan_id");p.add_argument("--request",required=True);p.add_argument("--state",required=True)
    p.add_argument("--local-app-data",required=True);p.add_argument("--credential-source",choices=["saved","environment"],default="saved")
    p=sub.add_parser("grounded-approve",help="Trusted human explicitly authorizes one reviewed isolated execution")
    p.add_argument("plan_id");p.add_argument("--state",required=True);p.add_argument("--intent",required=True)
    p.add_argument("--direction-change-authorized",action="store_true")
    p=sub.add_parser("grounded-run",help="Run the explicitly selected Bike-only time-weight adapter once; no generic fallback")
    p.add_argument("approval_id");p.add_argument("--state",required=True);p.add_argument("--train",required=True)
    p=sub.add_parser("insight-prepare",help="Offline question-focused reading scope; no full analysis required")
    p.add_argument("paper_id");p.add_argument("--context",required=True);p.add_argument("--evidence",nargs="+");p.add_argument("--visual-evidence",nargs="*")
    p=sub.add_parser("insight-request",help="Scope two paid insight calls; agent origin always remains pending")
    p.add_argument("bundle_id");p.add_argument("--origin",choices=["agent","user"],default="agent");p.add_argument("--model",required=True);p.add_argument("--intent")
    for command in ("insight-extract","insight-review"):
        p=sub.add_parser(command,help="Ideas or idea-specific critique; never training or whole-paper approval")
        p.add_argument("record_id");p.add_argument("--request",required=True);p.add_argument("--local-app-data",required=True)
        p.add_argument("--credential-source",choices=["saved","environment"],default="saved")
    p=sub.add_parser("corpus-prepare",help="Offline explicit multi-paper reading-role selection")
    p.add_argument("--context",required=True);p.add_argument("--papers",required=True)
    p=sub.add_parser("synthesis-request",help="Bind a user decision to an exact source corpus")
    p.add_argument("corpus_id");p.add_argument("--model",required=True);p.add_argument("--origin",choices=["agent","user"],default="agent");p.add_argument("--intent")
    for command in ("synthesis-generate","synthesis-review"):
        p=sub.add_parser(command,help="Tracked multi-paper idea synthesis/review; no execution")
        p.add_argument("record_id");p.add_argument("--request",required=True);p.add_argument("--local-app-data",required=True)
        p.add_argument("--credential-source",choices=["saved","environment"],default="saved")
    p=sub.add_parser("literature-register",help="Register discovery/partial reading, never queue or approved facts")
    p.add_argument("--note",required=True,help="JSON register_literature arguments")
    p=sub.add_parser("literature-find",help="Find literature pointers for this current experiment need")
    p.add_argument("--project",required=True);p.add_argument("--round",required=True);p.add_argument("--question",required=True)
    p.add_argument("--reason",required=True);p.add_argument("--query",required=True)
    p=sub.add_parser("literature-read-plan",help="Select one matching source and missing aspects, without reading execution")
    p.add_argument("need_id");p.add_argument("note_id");p.add_argument("--aspects",nargs="+",required=True);p.add_argument("--reason",required=True)
    p=sub.add_parser("experiment-questions",help="Stage 1 only: question drafts from structured experiment gaps, no retrieval")
    p.add_argument("--snapshot",required=True);p.add_argument("--output",help="Optional readable Markdown draft")
    p=sub.add_parser("need-prepare",help="Question-led local retrieval, no automatic reading")
    p.add_argument("questions_id");p.add_argument("question_id");p.add_argument("--snapshot",required=True)
    p.add_argument("--round-context");p.add_argument("--query",required=True);p.add_argument("--aspects",nargs="+",required=True);p.add_argument("--receipts",nargs="*",default=[]);p.add_argument("--aspect-scopes",help="JSON map: paper_content / experiment_applicability / empirical_effect / current_state")
    p=sub.add_parser("need-assess",help="Record explicit source-linked sufficiency assessment, not automatic semantic verification")
    p.add_argument("packet_id");p.add_argument("--snapshot",required=True);p.add_argument("--assessment",required=True)
    p=sub.add_parser("need-read",help="Select one literature pointer for unresolved aspects")
    p.add_argument("assessment_id");p.add_argument("note_id");p.add_argument("--snapshot",required=True)
    p.add_argument("--aspects",nargs="+",required=True);p.add_argument("--reason",required=True)
    p=sub.add_parser("need-read-scope",help="Prepare selected stored source sections for existing insight extraction")
    p.add_argument("reading_id");p.add_argument("--snapshot",required=True);p.add_argument("--evidence",nargs="+",required=True);p.add_argument("--visual-evidence",nargs="*")
    p=sub.add_parser("need-read-record",help="Record caller-reported source inspection, no fabricated model reading")
    p.add_argument("scope_id");p.add_argument("--snapshot",required=True);p.add_argument("--note",required=True)
    p=sub.add_parser("need-transfer-prepare",help="Prepare current-axis, baseline and no-change comparison")
    p.add_argument("assessment_id");p.add_argument("--snapshot",required=True);p.add_argument("--insight")
    p=sub.add_parser("need-transfer-review",help="Record a transfer judgment and archive reference-only cross-round memory")
    p.add_argument("packet_id");p.add_argument("--snapshot",required=True);p.add_argument("--review",required=True)
    p=sub.add_parser("need-result",help="Attach reported results or not-run status; never executes an experiment")
    p.add_argument("learning_id");p.add_argument("--result",required=True)
    p=sub.add_parser("need-consult-request",help="Prepare one-call frozen scope; agent default stays pending")
    p.add_argument("packet_kind",choices=["need_packet","transfer_packet"]);p.add_argument("packet_id");p.add_argument("--snapshot",required=True)
    p.add_argument("--model",required=True);p.add_argument("--origin",choices=["agent","user"],default="agent");p.add_argument("--intent")
    p=sub.add_parser("need-consult",help="Tracked approved sufficiency or transfer call, no automatic retry")
    p.add_argument("packet_id");p.add_argument("--snapshot",required=True);p.add_argument("--request",required=True)
    p.add_argument("--local-app-data",required=True);p.add_argument("--credential-source",choices=["saved","environment"],default="saved")
    p=sub.add_parser("need-search-request",help="Record pending user permission for missing external literature; no search")
    p.add_argument("assessment_id");p.add_argument("--snapshot",required=True);p.add_argument("--model",required=True)
    p=sub.add_parser("paper-policy",help="Inspect or configure per-request 700 KRW / daily 5000 KRW defaults")
    p.add_argument("--per-request-krw",type=int);p.add_argument("--daily-krw",type=int);p.add_argument("--krw-per-usd",type=int)
    p=sub.add_parser("paper-budget",help="Show shared request and KST daily commitments")
    p=sub.add_parser("research-need",help="Structured event-driven need gate, no automatic search")
    p.add_argument("--assessment",required=True)
    p=sub.add_parser("research-permission",help="Create pending permission request for a justified need")
    p.add_argument("gate_id")
    p=sub.add_parser("policy-review",help="Trusted user's explicit important-change decision")
    p.add_argument("review_id");p.add_argument("--decision",choices=["approve","hold","reject"],required=True);p.add_argument("--note",required=True)
    p=sub.add_parser("policy-review-show",help="Readable before/after review; no execution")
    p.add_argument("review_id");p.add_argument("--output")
    p=sub.add_parser("alternatives-prepare",help="Bounded direct/mechanism/analogy query plan")
    p.add_argument("gate_id");p.add_argument("--queries",required=True)
    p=sub.add_parser("alternatives-approve",help="Trusted user's approval of exact alternative query list")
    p.add_argument("plan_id");p.add_argument("--note",required=True)
    p=sub.add_parser("alternatives-run",help="Run approved Crossref metadata query list; no automatic LLM reading")
    p.add_argument("plan_id")
    p=sub.add_parser("search-flow-prepare",help="Bounded current-question search scope; agent origin remains pending")
    p.add_argument("--assessment",required=True);p.add_argument("--origin",choices=["user","agent"],default="agent");p.add_argument("--intent");p.add_argument("--model",default="gpt-5.5")
    for name in ("queries","discover","screen","acquire","show"):
        p=sub.add_parser("search-flow-"+name,help="One bounded stage, never retries or experimental execution")
        p.add_argument("workflow_id")
    p=sub.add_parser("reading-context-prepare",help="Freeze all extracted original text, not a claim of understanding")
    p.add_argument("paper_id");p.add_argument("--context",required=True)
    p=sub.add_parser("reading-deep-prepare",help="Bind whole-context mapping to focused text and essential images")
    p.add_argument("context_id");p.add_argument("bundle_id");p.add_argument("--goal",required=True);p.add_argument("--critical-visuals",nargs="*",default=[])
    p=sub.add_parser("reading-request",help="Exact reading packet approval; agent origin remains pending")
    p.add_argument("packet_id");p.add_argument("--kind",choices=["reading_context_packet","deep_reading_packet"],required=True)
    p.add_argument("--origin",choices=["user","agent"],default="agent");p.add_argument("--intent");p.add_argument("--model",default="gpt-5.5")
    for name in ("quote","run"):
        p=sub.add_parser("reading-"+name,help="Preflight or single tracked reading call with shared budget")
        p.add_argument("packet_id");p.add_argument("--kind",choices=["reading_context_packet","deep_reading_packet"],required=True)
        if name=="run":p.add_argument("--request",required=True)
        p.add_argument("--local-app-data",required=True);p.add_argument("--credential-source",choices=["saved","environment"],default="saved")
        p.add_argument("--max-output-tokens",type=int,default=2400);p.add_argument("--max-input-bytes",type=int,default=90000)
    p=sub.add_parser("reading-gate",help="Source-bound paper adoption readiness; never execution authority")
    p.add_argument("bundle_id");p.add_argument("--reading-context");p.add_argument("--deep-reading")
    p=sub.add_parser("reading-show")
    p.add_argument("record_id");p.add_argument("--kind",choices=["paper_context","deep_reading"],required=True);p.add_argument("--output")
    p=sub.add_parser('source-check-prepare',help='Prepare title-page and provenance review; never adopt a PDF by filename')
    p.add_argument('paper_id')
    p=sub.add_parser('source-check-request',help='Source identity check permission; agent default stays pending')
    p.add_argument('packet_id');p.add_argument('--model',required=True);p.add_argument('--origin',choices=['agent','user'],default='agent');p.add_argument('--intent')
    p=sub.add_parser('source-check-run',help='Tracked, approved paper identity check, no report fallback')
    p.add_argument('packet_id');p.add_argument('--request',required=True);p.add_argument('--local-app-data',required=True)
    p.add_argument('--credential-source',choices=['saved','environment'],default='saved');p.add_argument('--max-output-tokens',type=int,default=2400)
    p=sub.add_parser('source-review',help='Trusted local reviewer only: explicit publication identity and exact front-matter citations')
    p.add_argument('paper_id');p.add_argument('--assessment',required=True);p.add_argument('--note',required=True)
    p=sub.add_parser('source-status');p.add_argument('paper_id')
    parser.add_argument("--operation",help="Same ID for every paid stage of one experiment question")
    parser.add_argument("--policy-ledger",help="Explicit central ledger directory; default shared across knowledge stores")
    p=sub.add_parser('exploration-create',help='Freeze a reviewed paper-derived idea and task-specific trial criteria; no execution')
    p.add_argument('--spec',required=True)
    for name in ('propose','result','conclude'):
        p=sub.add_parser('exploration-'+name,help='Record one bounded lifecycle step; no API or experiment execution')
        p.add_argument('family_id');p.add_argument('--spec',required=True)
    p=sub.add_parser('exploration-review',help='Trusted user review of the exact current isolated trial proposal')
    p.add_argument('family_id');p.add_argument('--attempt',required=True);p.add_argument('--decision',choices=['approve','reject'],required=True);p.add_argument('--note',required=True)
    p=sub.add_parser('exploration-show');p.add_argument('family_id');p.add_argument('--format',choices=['json','markdown'],default='json')
    p=sub.add_parser('exploration-search-brief');p.add_argument('--project',required=True);p.add_argument('--question',required=True)
    p=sub.add_parser('readiness-prepare',help='Offline source/local prerequisite and optional component quality assessment')
    p.add_argument('--spec',required=True)
    p=sub.add_parser('readiness-show');p.add_argument('readiness_id')
    p=sub.add_parser('axis-scope-prepare',help='Register an explicit caller-supplied current-axis snapshot; no live-agent connection')
    p.add_argument('--spec',required=True);p.add_argument('--parent');p.add_argument('--transition')
    p=sub.add_parser('axis-scope-show');p.add_argument('scope_id')
    p=sub.add_parser('axis-transition-propose');p.add_argument('scope_id');p.add_argument('--spec',required=True)
    p=sub.add_parser('axis-transition-review',help='Trusted user decision on a concrete axis transition, never a model self-approval')
    p.add_argument('transition_id');p.add_argument('--decision',choices=['approve','hold','reject'],required=True);p.add_argument('--note',required=True)
    p=sub.add_parser('context-review-prepare',help='Offline task-declared condition comparison; no experiment or API')
    p.add_argument('--spec',required=True)
    p=sub.add_parser('context-review-show');p.add_argument('review_id')
    p=sub.add_parser('paper-start',help='Start a persistent paper request; creates/reuses a separate project knowledge space')
    p.add_argument('--spec',required=True);p.add_argument('--intent',required=True);p.add_argument('--request-key')
    p=sub.add_parser('paper-context',help='Supply missing context before any paid step')
    p.add_argument('run_id');p.add_argument('--values',required=True);p.add_argument('--note',required=True)
    p=sub.add_parser('paper-grant',help='Trusted user permits the frozen external scope; budget limits remain')
    p.add_argument('run_id');p.add_argument('--note',required=True)
    p=sub.add_parser('paper-run',help='Advance until result, review, context or budget wait; never train')
    p.add_argument('run_id');p.add_argument('--local-app-data');p.add_argument('--credential-source',choices=['saved','environment'],default='saved')
    p.add_argument('--max-output-tokens',type=int,default=4000);p.add_argument('--max-input-bytes',type=int,default=60000);p.add_argument('--max-steps',type=int,default=100)
    p=sub.add_parser('paper-show');p.add_argument('run_id')
    p=sub.add_parser('paper-resume');p.add_argument('run_id');p.add_argument('--note',required=True)
    p=sub.add_parser('paper-recover',help='Mark an interrupted/uncertain step for manual receipt reconciliation; never retry it')
    p.add_argument('run_id');p.add_argument('--note',required=True)
    p=sub.add_parser('paper-review',help='Trusted user reviews concrete plan/wiki; approval never executes experiments')
    p.add_argument('run_id');p.add_argument('--decision',choices=['approve','hold','reject'],required=True);p.add_argument('--note',required=True)
    p=sub.add_parser('candidate-register',help='Record candidate primary original sources and lineage')
    p.add_argument('--spec',required=True)
    p=sub.add_parser('candidate-attempt',help='Append an immutable trial result to an existing candidate')
    p.add_argument('--spec',required=True)
    p=sub.add_parser('candidate-graph',help='Export project-scoped candidate lineage and original-source edges')
    p.add_argument('--project',required=True)
    p=sub.add_parser('observation-record',help='Record measurements, comparison context and a readable explanation')
    p.add_argument('--spec',required=True)
    p=sub.add_parser('record-explain',help='Attach a versioned source-bound explanation to a historical record')
    p.add_argument('--spec',required=True)
    args=parser.parse_args(argv)
    try:
        store=Store(args.data)
        if args.command in {'grounded-request','grounded-generate','grounded-review','grounded-approve','grounded-run','plan','plan-review','plans-ready','audit-protocol','audit-run'}:
            raise ValueError('Legacy planning CLI is history-only under paper-only policy; use source-check and discussion workflow with separate trial-value assessment. No automatic execution adapter is enabled.')
        local = None
        if getattr(args,"local_app_data",None):
            from .local_app import load_local_app_settings
            local = load_local_app_settings(args.local_app_data,credential_source=args.credential_source)
        def ocr_context():
            if not getattr(args,"ocr_runtime",None):return nullcontext()
            from .ocr_runtime import configured_ocr
            return configured_ocr(args.ocr_runtime)
        def read_json(path):
            return json.loads(Path(path).read_text(encoding="utf-8-sig"))
        from .paper_budget import PaperBudget,PolicyProvider
        def operation_budget():
            return PaperBudget(args.operation,ledger=Store(args.policy_ledger) if args.policy_ledger else None)
        def local_provider(model):
            if local is not None and model != local.model:
                raise ValueError("Approved model differs from local app high-cost policy")
            from .analysis import OpenAIProvider
            return PolicyProvider(OpenAIProvider(model,api_key=local.api_key if local else None,max_output_tokens=getattr(args,"max_output_tokens",4000)),operation_budget(),max_input_bytes=getattr(args,"max_input_bytes",60000))
        if args.command in {'observation-record','record-explain'}:
            from .experiment_explanation import record_observation,attach_explanation
            output=(record_observation if args.command=='observation-record' else attach_explanation)(store,**read_json(args.spec))
        elif args.command in {'candidate-register','candidate-attempt','candidate-graph'}:
            from .candidate_lineage import register_candidate,record_attempt,graph
            if args.command=='candidate-graph':output=graph(store,args.project)
            elif args.command=='candidate-register':output=register_candidate(store,**read_json(args.spec))
            else:output=record_attempt(store,**read_json(args.spec))
        elif args.command in {'paper-start','paper-context','paper-grant','paper-run','paper-show','paper-resume','paper-recover','paper-review'}:
            from . import paper_service as ps
            from .service_runtime import ServiceRuntime
            def service_provider(operation):
                from .analysis import OpenAIProvider
                if local is not None and local.model!='gpt-5.5':raise ValueError('Configured high-cost model differs from approved model')
                return PolicyProvider(OpenAIProvider('gpt-5.5',api_key=local.api_key if local else None,max_output_tokens=getattr(args,'max_output_tokens',4000)),
                    PaperBudget(operation,ledger=Store(args.policy_ledger) if args.policy_ledger else None),max_input_bytes=getattr(args,'max_input_bytes',60000))
            # Experimental, opt-in via env var only: skip candidates with no acquirable
            # open-access PDF before screening, instead of screening then often failing
            # acquisition. Off by default; not a persisted request/policy setting.
            runtime=ServiceRuntime(store,service_provider,
                transports={'require_resolvable_pdf':os.environ.get('RESEARCH_KNOWLEDGE_REQUIRE_RESOLVABLE_PDF')=='1'})
            if args.command=='paper-start':r=ps.start(store,read_json(args.spec),intent=args.intent,request_key=args.request_key)
            elif args.command=='paper-context':r=ps.supply_context(store,args.run_id,read_json(args.values),note=args.note)
            elif args.command=='paper-grant':r=ps.grant_external(store,args.run_id,note=args.note)
            elif args.command=='paper-run':r=ps.advance(store,args.run_id,runtime,max_steps=args.max_steps)
            elif args.command=='paper-resume':r=ps.resume(store,args.run_id,note=args.note)
            elif args.command=='paper-recover':r=ps.recover_uncertain(store,args.run_id,note=args.note)
            elif args.command=='paper-review':r=ps.review(store,args.run_id,decision=args.decision,note=args.note,runtime=runtime)
            else:r=ps.checked(store,args.run_id)
            budget=PaperBudget(r['operation_id'],ledger=Store(args.policy_ledger) if args.policy_ledger else None).report()
            output=ps.report(store,r['id'],budget=budget)
            output['budget']=budget
        elif args.command.startswith('axis-'):
            from . import axis_scope as ax
            if args.command=='axis-scope-prepare':output=ax.register(store,spec=read_json(args.spec),parent_scope_id=args.parent,transition_id=args.transition)
            elif args.command=='axis-scope-show':output=ax.checked(store,args.scope_id)
            elif args.command=='axis-transition-propose':output=ax.propose_transition(store,args.scope_id,**read_json(args.spec))
            else:output=ax.review_transition(store,args.transition_id,decision=args.decision,note=args.note)
        elif args.command in {'readiness-prepare','readiness-show'}:
            from . import application_readiness as ar
            output=ar.create(store,**read_json(args.spec)) if args.command=='readiness-prepare' else ar.checked(store,args.readiness_id)
        elif args.command.startswith('exploration-'):
            from . import exploration as ex
            if args.command=='exploration-create':output=ex.create_family(store,**read_json(args.spec))
            elif args.command=='exploration-propose':output=ex.propose_attempt(store,args.family_id,**read_json(args.spec))
            elif args.command=='exploration-result':output=ex.record_result(store,args.family_id,**read_json(args.spec))
            elif args.command=='exploration-conclude':output=ex.conclude(store,args.family_id,**read_json(args.spec))
            elif args.command=='exploration-review':output=ex.review_attempt(store,args.family_id,attempt_id=args.attempt,decision=args.decision,note=args.note)
            elif args.command=='exploration-search-brief':output=ex.search_brief(store,args.project,args.question)
            else:output=ex.markdown(store,args.family_id) if args.format=='markdown' else ex.view(store,args.family_id)
        elif args.command in {'source-check-prepare','source-check-request','source-check-run','source-review','source-status'}:
            from . import source_policy as sp
            if args.command=='source-check-prepare':output=sp.prepare(store,args.paper_id)
            elif args.command=='source-check-request':output=sp.request_check(store,args.packet_id,model=args.model,origin=args.origin,intent=args.intent)
            elif args.command=='source-check-run':
                req=store.get('request',args.request)
                output=sp.run_check(store,args.packet_id,request_id=args.request,provider=local_provider(req['scope']['model']))
            elif args.command=='source-review':output=sp.record_assessment(store,args.paper_id,read_json(args.assessment),note=args.note)
            else:output=sp.eligibility(store,args.paper_id)
        elif args.command=="attach":
            context=context_file(args.context)
            req=create_request(store,origin="user",operation="analyze",question=context["question"],reason=context.get("feedback") or "User attached paper",
                               paper_sha=digest(Path(args.pdf).read_bytes()),intent=args.intent,external=args.external,model=args.model or (local.model if local else None),
                               max_calls=args.max_calls,max_images=args.max_images)
            with ocr_context(), measured_stage(store,"pdf_extraction",request_id=req["id"],experiment_id=context["experiment_id"]):
                paper=extract_pdf(store,args.pdf,req["id"],language=args.language)
            result=analyze(store,paper["id"],req["id"],context,use_external=args.external,
                           provider=local_provider(req["scope"]["model"]) if args.external else None,visual_evidence_ids=args.visual_evidence,coverage_mode=args.coverage)
            output={"request":req["id"],"paper":compact(paper),"analysis":result}
        elif args.command=="request":
            output=create_request(store,origin=args.origin,operation=args.operation,question=args.question,reason=args.reason,
                                  paper_sha=digest(Path(args.pdf).read_bytes()) if args.pdf else None,intent=args.intent,
                                  external=args.external,model=args.model,max_calls=args.max_calls,max_images=args.max_images)
        elif args.command in {"approve","deny"}:
            output=decide(store,args.request_id,approve=args.command=="approve",note=args.note)
        elif args.command=="ingest":
            with ocr_context(), measured_stage(store,"pdf_extraction",request_id=args.request):
                output=compact(extract_pdf(store,args.pdf,args.request,language=args.language))
        elif args.command=="analyze":
            req=store.get("request",args.request)
            output=analyze(store,args.paper_id,args.request,context_file(args.context),use_external=args.external,
                           provider=local_provider(req["scope"]["model"]) if args.external else None,visual_evidence_ids=args.visual_evidence,coverage_mode=args.coverage)
        elif args.command=="experiment-questions":
            from .questioning import prepare_questions,questions_markdown
            output=prepare_questions(store,read_json(args.snapshot))
            if args.output:
                Path(args.output).write_text(questions_markdown(output),encoding="utf-8")
        elif args.command.startswith("need-"):
            from . import need_workflow as nw
            snapshot=read_json(args.snapshot) if hasattr(args,"snapshot") else None
            if args.command=="need-prepare":
                output=nw.prepare_need(store,questions_id=args.questions_id,question_id=args.question_id,snapshot=snapshot,query=args.query,required_aspects=args.aspects,reading_receipt_ids=args.receipts,aspect_scopes=read_json(args.aspect_scopes) if args.aspect_scopes else None,round_context_id=args.round_context)
            elif args.command=="need-assess":
                output=nw.assess_need(store,args.packet_id,snapshot=snapshot,assessment=read_json(args.assessment))
            elif args.command=="need-read":
                output=nw.propose_reading(store,args.assessment_id,snapshot=snapshot,note_id=args.note_id,required_aspects=args.aspects,reason=args.reason)
            elif args.command=="need-read-scope":
                output=nw.prepare_targeted_bundle(store,args.reading_id,snapshot=snapshot,evidence_ids=args.evidence,visual_evidence_ids=args.visual_evidence)
            elif args.command=="need-read-record":
                output=nw.record_reading(store,args.scope_id,snapshot=snapshot,**read_json(args.note))
            elif args.command=="need-transfer-prepare":
                output=nw.prepare_transfer(store,args.assessment_id,snapshot=snapshot,insight_id=args.insight)
            elif args.command=="need-transfer-review":
                output=nw.review_transfer(store,args.packet_id,snapshot=snapshot,review=read_json(args.review))
            elif args.command=="need-result":
                output=nw.record_learning_result(store,args.learning_id,**read_json(args.result))
            elif args.command=="need-consult-request":
                output=nw.request_consultation(store,args.packet_kind,args.packet_id,snapshot=snapshot,model=args.model,origin=args.origin,intent=args.intent)
            elif args.command=="need-search-request":
                output=nw.request_missing_knowledge(store,args.assessment_id,snapshot=snapshot,model=args.model)
            elif args.command=="need-consult":
                req=store.get("request",args.request)
                output=nw.run_consultation(store,args.packet_id,snapshot=snapshot,request_id=args.request,provider=local_provider(req["scope"]["model"]))
        elif args.command=="literature-register":
            from .literature import register_literature
            output=register_literature(store,**read_json(args.note))
        elif args.command=="literature-find":
            from .literature import lookup_for_need
            output=lookup_for_need(store,project_id=args.project,round_id=args.round,question=args.question,reason=args.reason,query=args.query)
        elif args.command=="literature-read-plan":
            from .literature import propose_need_reading
            output=propose_need_reading(store,args.need_id,args.note_id,required_aspects=args.aspects,reason=args.reason)
        elif args.command=="corpus-prepare":
            from .synthesis import prepare_corpus
            output=prepare_corpus(store,context=read_json(args.context),papers=read_json(args.papers))
        elif args.command=="synthesis-request":
            from .synthesis import request_synthesis
            output=request_synthesis(store,args.corpus_id,origin=args.origin,model=args.model,intent=args.intent)
        elif args.command in {"synthesis-generate","synthesis-review"}:
            from .synthesis import synthesize,review_synthesis
            req=store.get('request',args.request)
            function=synthesize if args.command=="synthesis-generate" else review_synthesis
            output=function(store,args.record_id,request_id=args.request,provider=local_provider(req['scope']['model']))
        elif args.command=="insight-prepare":
            from .insights import prepare_insight
            output=prepare_insight(store,paper_id=args.paper_id,context=read_json(args.context),evidence_ids=args.evidence,visual_evidence_ids=args.visual_evidence)
        elif args.command=="insight-request":
            from .insights import request_insight
            output=request_insight(store,args.bundle_id,origin=args.origin,model=args.model,intent=args.intent)
        elif args.command in {"insight-extract","insight-review"}:
            from .insights import extract_insights,review_insights
            req=store.get('request',args.request)
            function=extract_insights if args.command=="insight-extract" else review_insights
            output=function(store,args.record_id,request_id=args.request,provider=local_provider(req['scope']['model']))
        elif args.command=="grounded-request":
            from .autoplanning import request_planning
            output=request_planning(store,context_id=args.context,analysis_id=args.analysis,origin=args.origin,model=args.model,intent=args.intent)
        elif args.command=="grounded-generate":
            from .autoplanning import generate_plan
            req=store.get('request',args.request)
            output=generate_plan(store,request_id=args.request,context_id=args.context,analysis_id=args.analysis,current_state=read_json(args.state),protocol_options=read_json(args.protocols),provider=local_provider(req['scope']['model']))
        elif args.command=="grounded-review":
            from .autoplanning import review_generated_plan
            req=store.get('request',args.request)
            output=review_generated_plan(store,args.plan_id,request_id=args.request,current_state=read_json(args.state),provider=local_provider(req['scope']['model']))
        elif args.command=="grounded-approve":
            from .autoplanning import approve_plan_execution
            output=approve_plan_execution(store,args.plan_id,current_state=read_json(args.state),user_intent=args.intent,direction_change_authorized=args.direction_change_authorized)
        elif args.command=="grounded-run":
            from .autoplanning import execute_plan
            output=execute_plan(store,args.approval_id,current_state=read_json(args.state),train_csv=args.train)
        elif args.command=='context-review-prepare':
            from .context_review import prepare
            output=prepare(store,**read_json(args.spec))
        elif args.command=='context-review-show':
            from .context_review import projection
            output=projection(store,args.review_id)
        elif args.command=="discussion-prepare":
            from .experiment_plans import prepare_packet
            output=prepare_packet(store,args.bundle_id,observations=read_json(args.observations),proposal_options=read_json(args.options),reading_context_id=args.reading_context,deep_reading_id=args.deep_reading,axis_scope_id=args.axis_scope,change_spec=read_json(args.change_spec) if args.change_spec else None,readiness_id=args.readiness,proposed_stage=args.proposed_stage,context_review_id=args.context_review)
        elif args.command=="discussion-review-prepare":
            from .experiment_plans import review_packet
            output=review_packet(store,args.plan_id)
        elif args.command=="discussion-request":
            from .experiment_plans import request_plan
            output=request_plan(store,args.packet_id,kind=args.kind,model=args.model,origin=args.origin,intent=args.intent)
        elif args.command=="discussion-run":
            from .experiment_plans import run_plan
            from .analysis import OpenAIProvider
            from .validation_budget import BoundedProvider
            from .approval import authorize
            req=authorize(store,args.request,operation='consult',external=True)
            if local is None or req['scope']['model']!=local.model:raise ValueError('Explicit approved high-cost model and local API settings required')
            output=run_plan(store,args.packet_id,request_id=args.request,provider=local_provider(local.model))
        elif args.command=="discussion-show":
            from .plan_memory import plan_view,checked_review,checked_outcome,plan_markdown,review_markdown,outcome_markdown
            if args.format=='markdown':
                render={'experiment_plan':plan_markdown,'experiment_plan_review':review_markdown,'experiment_plan_outcome':outcome_markdown}[args.kind]
                text=render(store,args.record_id)
                if args.output:Path(args.output).write_text(text,encoding='utf-8')
                print(text);return 0
            if args.kind=='experiment_plan':output=plan_view(store,args.record_id)
            else:
                check=checked_review if args.kind=='experiment_plan_review' else checked_outcome
                try:check(store,args.record_id);fresh=True
                except (ValueError,KeyError):fresh=False
                output={'record':store.get(args.kind,args.record_id),'sources_current':fresh,'execution_authority':False}
            if args.output:Path(args.output).write_text(dump(output),encoding='utf-8')
        elif args.command=="discussion-archive":
            from .plan_memory import archive_plan
            output=archive_plan(store,args.plan_id)
        elif args.command=="discussion-outcome":
            from .plan_memory import record_outcome
            output=record_outcome(store,args.plan_id,**read_json(args.report))
        elif args.command.startswith('wiki-'):
            from . import llm_wiki as lw
            if args.command=='wiki-prepare':output=lw.prepare(store,project_id=args.project,topic=args.topic,question=args.question,sources=read_json(args.sources),related_pages=args.related)
            elif args.command=='wiki-request':output=lw.request_update(store,args.packet_id,model=args.model,origin=args.origin,intent=args.intent)
            elif args.command=='wiki-propose':output=lw.propose(store,args.packet_id,content=read_json(args.content))
            elif args.command=='wiki-apply':
                from .research_policy import apply_wiki
                output=apply_wiki(store,args.change_id,args.review)
            elif args.command=='wiki-lint':output=lw.lint(store,args.project)
            elif args.command=='wiki-show':
                output=lw.view(store,args.page_id) if args.format=='json' else lw.markdown(store,args.page_id)
                if args.output:Path(args.output).write_text(output if isinstance(output,str) else dump(output),encoding='utf-8')
            elif args.command=='wiki-generate':
                from .analysis import OpenAIProvider
                from .validation_budget import BoundedProvider
                from .approval import authorize
                req=authorize(store,args.request,operation='consult',external=True)
                if local is None or req['scope']['model']!=local.model:raise ValueError('Explicit approved high-cost model and API settings required')
                output=lw.generate(store,args.packet_id,request_id=args.request,provider=local_provider(local.model))
        elif args.command=='oa-resolve':
            from .acquisition import resolve_public_pdf
            output=resolve_public_pdf(args.identifier)
        elif args.command=='oa-fetch':
            from .acquisition import fetch
            output=fetch(store,args.url,args.request)
        elif args.command=='semantic-search':
            if not args.intent.strip() or local is None:raise ValueError('Explicit paid embedding intent and credential settings required')
            from .semantic import hybrid_search
            from .spending import Budget
            from openai import OpenAI
            output=hybrid_search(store,args.project,args.query,client=OpenAI(api_key=local.api_key,max_retries=0,timeout=60),budget=operation_budget())
        elif args.command in {'paper-policy','paper-budget'}:
            from .paper_budget import settings,configure,ROOT
            ledger=Store(args.policy_ledger) if args.policy_ledger else Store(ROOT/'data/policy-ledger')
            if args.command=='paper-budget':output=PaperBudget(args.operation,ledger=ledger).report()
            else:
                values={k:getattr(args,k) for k in ('per_request_krw','daily_krw','krw_per_usd') if getattr(args,k) is not None}
                output=configure(ledger,**values) if values else settings(ledger)
        elif args.command=='research-need':
            from .research_policy import check_need
            output=check_need(store,read_json(args.assessment))
        elif args.command=='research-permission':
            from .research_policy import request_permission
            output=request_permission(store,args.gate_id)
        elif args.command=='policy-review':
            from .research_policy import decide_review
            output=decide_review(store,args.review_id,args.decision,args.note)
        elif args.command=='policy-review-show':
            from .research_policy import review_markdown
            output=review_markdown(store,args.review_id)
            if args.output:Path(args.output).write_text(output,encoding='utf-8')
        elif args.command=='alternatives-prepare':
            from .research_policy import alternative_plan
            output=alternative_plan(store,args.gate_id,read_json(args.queries))
        elif args.command=='alternatives-approve':
            from .research_policy import approve_alternatives
            output=approve_alternatives(store,args.plan_id,args.note)
        elif args.command=='alternatives-run':
            from .research_policy import run_alternatives
            output=run_alternatives(store,args.plan_id)
        elif args.command=="search-flow-prepare":
            from .search_workflow import prepare
            output=prepare(store,read_json(args.assessment),operation_id=args.operation,origin=args.origin,intent=args.intent,model=args.model)
        elif args.command.startswith("search-flow-"):
            from . import search_workflow as sw
            from .experiment_plans import record
            w=record(store,"search_workflow",args.workflow_id)
            if args.command=="search-flow-queries":output=sw.generate_queries(store,w["id"],provider=local_provider("gpt-5.5"))
            elif args.command=="search-flow-discover":output=sw.discover_candidates(store,w["id"])
            elif args.command=="search-flow-screen":output=sw.screen(store,w["id"],provider=local_provider("gpt-5.5"))
            elif args.command=="search-flow-acquire":output=sw.acquire_selected(store,w["id"])
            else:output=w
        elif args.command.startswith("reading-"):
            from . import reading_context as rc
            if args.command=="reading-context-prepare":output=rc.prepare_context(store,paper_id=args.paper_id,context=read_json(args.context),operation_id=args.operation)
            elif args.command=="reading-deep-prepare":output=rc.prepare_deep(store,args.context_id,args.bundle_id,reading_goal=args.goal,critical_visual_ids=args.critical_visuals,operation_id=args.operation)
            elif args.command=="reading-request":output=rc.request_reading(store,args.packet_id,kind=args.kind,model=args.model,origin=args.origin,intent=args.intent)
            elif args.command=="reading-quote":output=rc.quote_call(store,args.packet_id,kind=args.kind,provider=local_provider("gpt-5.5"))
            elif args.command=="reading-run":output=rc.run_reading(store,args.packet_id,kind=args.kind,request_id=args.request,provider=local_provider("gpt-5.5"))
            elif args.command=="reading-gate":output=rc.application_gate(store,args.bundle_id,context_id=args.reading_context,deep_id=args.deep_reading)
            else:
                output=rc.markdown(store,args.kind,args.record_id)
                if args.output:Path(args.output).write_text(output,encoding="utf-8")
        elif args.command=="memory-bind":
            from .round_memory import bind_knowledge
            output=bind_knowledge(store,args.project,args.kind,args.record_id)
        elif args.command=="memory-search":
            from .round_memory import search_memory
            output=search_memory(store,args.project,args.query,limit=args.limit)
        elif args.command=="round-context":
            from .round_memory import prepare_round_context,round_context_markdown
            output=prepare_round_context(store,project_id=args.project,round_id=args.round,question=args.question,constraints=read_json(args.constraints))
            if args.output:Path(args.output).write_text(round_context_markdown(output),encoding="utf-8")
        elif args.command=="round-context-check":
            from .round_memory import validate_round_context
            output=validate_round_context(store,args.context_id)
        elif args.command=="search":
            output=store.search(args.query,args.limit,args.paper)
        elif args.command=="hypothesis":
            output=add_user_hypothesis(store,paper_id=args.paper_id,context=context_file(args.context),title=args.title,change=args.change,
                                       evidence_ids=args.evidence,conditions=args.conditions,test=args.test,reject_if=args.reject_if)
        elif args.command=="result":
            output=record_result(store,args.hypothesis_id,experiment_id=args.experiment,outcome=args.outcome,
                                 metrics=json.loads(Path(args.metrics).read_text(encoding="utf-8-sig")),note=args.note)
        elif args.command=="export":
            with measured_stage(store,"wiki_export"):
                output=export_wiki(store,args.vault)
        elif args.command=="prepare":
            from .passages import prepare_paper
            output=prepare_paper(store,args.paper_id)
        elif args.command=="query-plan":
            from .retrieval import expand_query
            output=expand_query(args.query)
        elif args.command=="review":
            from .review import review_analysis
            output=review_analysis(store,args.analysis_id,claim_ids=args.claims,hypothesis_ids=args.hypotheses,
                                  approve=args.decision=="approve",note=args.note,source_checked=args.source_checked)
        elif args.command=="ready":
            from .review import planning_hypotheses
            output=planning_hypotheses(store)
        elif args.command=="audit-protocol":
            from .experiment import create_audit_protocol
            output=create_audit_protocol(store,read_json(args.protocol),analysis_id=args.analysis,critique_task_id=args.critique)
        elif args.command=="audit-run":
            from .experiment import run_audit
            output=run_audit(store,args.protocol_id,train_csv=args.train)
        elif args.command=="discover":
            from .discovery import discover
            output=discover(store,args.request,query=args.query,limit=args.limit)
        elif args.command=="screen":
            from .discovery import screen_candidates
            req=store.get("request",args.request)
            output=screen_candidates(store,args.record_id,request_id=args.request,provider=local_provider(req["scope"]["model"]),experiment_context=context_file(args.context))
        elif args.command=="critique":
            from .critique import critique_analysis
            req=store.get("request",args.request)
            output=critique_analysis(store,args.record_id,request_id=args.request,provider=local_provider(req["scope"]["model"]),protocol=read_json(args.context))
        elif args.command=="usage":
            report=usage_report(store,request_id=args.request,paper_id=args.paper,experiment_id=args.experiment)
            output=report_markdown(report) if args.format=="markdown" else report
            if args.output:
                Path(args.output).write_text(output if isinstance(output,str) else dump(output),encoding="utf-8")
        elif args.command=="local-app-info":
            output=local.public()
        elif args.command=="plan":
            from .planning import propose_plan
            output=propose_plan(store,args.hypothesis_id,state_snapshot=read_json(args.state),assessment=read_json(args.assessment),round_context_id=args.round_context)
        elif args.command=="plan-review":
            from .planning import review_plan
            output=review_plan(store,args.plan_id,approve=args.decision=="approve",note=args.note,current_state=read_json(args.state),
                               direction_change_authorized=args.direction_change_authorized)
        elif args.command=="plans-ready":
            from .planning import ready_plans
            output=ready_plans(store,current_state=read_json(args.state))
        elif args.command=="reindex":
            output=store.rebuild_index()
        else:
            output=[compact(p) if args.kind=="paper" else p for p in store.all(args.kind)]
        print(output if isinstance(output,str) else dump(output))
        if isinstance(output,dict) and (output.get("status")=="failed" or output.get("analysis",{}).get("status")=="failed"):
            return 1
        return 0
    except (ValueError,PermissionError,FileNotFoundError) as exc:
        print(dump({"status":"blocked_or_invalid","error":str(exc)}),file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
