"""Question-specific incremental reading value, before paid full-text interpretation."""
from copy import deepcopy
from .contracts import obj,array,STRING,STRINGS
from .insights import require_text

VERSION=2
VALUES={'potential_gain','needs_brief_check','no_additional_value','not_relevant'}
CONTRIBUTIONS={'method','failure_explanation','applicability_condition','evaluation_method','counterevidence'}
COMPARISONS={'additional_contribution','method_known_other_contribution','fully_covered','unknown'}
SCHEMA=obj({'verdict':{'type':'string','enum':sorted(VALUES)},
 'question_id':STRING,'comparison':{'type':'string','enum':sorted(COMPARISONS)},
 'expected_contributions':array({'type':'string','enum':sorted(CONTRIBUTIONS)}),
 'delta':STRING,'context_refs':STRINGS,
 'metadata_fields':dict(array({'type':'string','enum':['title','abstract']}),minItems=1,maxItems=2),
 'check_question':STRING,'stop_if':STRING,'reason':STRING,
 'claim_status':{'type':'string','enum':['metadata_hypothesis_not_verified']}})

INSTRUCTIONS=(' Evaluate incremental READING value before selecting any paper for inspection. '
 'Compare each candidate to reading_value_context baseline, known knowledge and prior attempts, not just topic relevance. '
 'Set question_id to the current question id. Separately, set context_refs to the IDs of the context records (reading_value_context.records) actually relied on; '
 'context_refs must never include the question id itself, only record IDs. Name the metadata fields used; never invent a prior attempt or metadata result. '
 'potential_gain requires a plausible additional contribution supported by an abstract and a recorded comparison, not proven performance improvement. '
 'A known method can still add failure explanations, applicability conditions, evaluation methods or counterevidence. '
 'Fully covered contributions with no remaining gap are no_additional_value: register_only or reject, never inspect_now. '
 'Unknown history is not proof of novelty or proof of redundancy. When history is unknown, baseline absent or metadata insufficient, '
 'use needs_brief_check with a precise confirmation question and a stop condition; do not pretend to have read the paper. '
 'needs_brief_check may be inspect_now for bounded confirmation or register_only; not_relevant must be reject. '
 'All reading-value claims remain metadata_hypothesis_not_verified. Zero selections is valid. '
 'A reading candidate is not an adopted paper, an experiment plan or execution permission.')

def context(assessment):
    value=deepcopy(assessment.get('reading_value_context'))
    if not isinstance(value,dict):raise ValueError('Current question, baseline, knowledge and prior-attempt context required before search')
    if value.get('history_coverage') not in {'complete','partial','unknown'}:raise ValueError('Explicit history coverage required')
    questions=value.get('questions');records=value.get('records')
    if not isinstance(questions,list) or not questions:raise ValueError('Unresolved experiment questions required')
    if not isinstance(records,list):raise ValueError('Explicit known records required; empty means unknown, not untried')
    seen=set()
    for q in questions:
        require_text(q,('id','question'))
        if q['id'] in seen:raise ValueError('Duplicate reading question ID')
        seen.add(q['id'])
    if assessment['question'] not in {q['question'] for q in questions}:raise ValueError('Reading questions must include the current experiment question')
    seen=set()
    for row in records:
        require_text(row,('id','statement','provenance'))
        if row.get('kind') not in {'baseline','knowledge','prior_attempt'}:raise ValueError('Unknown reading context record kind')
        if row['id'] in seen:raise ValueError('Duplicate reading context record ID')
        seen.add(row['id'])
    return value

def validate(value,ctx,candidate,*,action,relevance):
    require_text(value,('question_id','delta','check_question','stop_if','reason'))
    if value.get('verdict') not in VALUES or value.get('comparison') not in COMPARISONS:raise ValueError('Explicit incremental reading-value judgment required')
    if value.get('claim_status')!='metadata_hypothesis_not_verified':raise ValueError('Metadata does not establish verified contribution')
    if value['question_id'] not in {q['id'] for q in ctx['questions']}:raise ValueError('Reading value cites an unknown current question')
    ids={row['id'] for row in ctx['records']};refs=value['context_refs']
    if not isinstance(refs,list):raise ValueError('Reading value cites unknown or duplicate context records')
    # The question id is a separate field (already checked above); tolerate a model that
    # also echoes it here instead of failing an otherwise-valid, paid screening call.
    refs=[r for r in refs if r!=value['question_id']]
    if len(refs)!=len(set(refs)) or not set(refs)<=ids:raise ValueError('Reading value cites unknown or duplicate context records')
    kinds=value['expected_contributions'];fields=value['metadata_fields']
    if not isinstance(kinds,list) or len(kinds)!=len(set(kinds)) or not set(kinds)<=CONTRIBUTIONS:raise ValueError('Explicit distinct contribution kinds required')
    if not isinstance(fields,list) or not fields or len(fields)!=len(set(fields)) or not set(fields)<={'title','abstract'}:raise ValueError('Unknown metadata basis')
    # A model commonly reports the full ['title','abstract'] pair out of habit even when a
    # candidate's abstract metadata is actually empty (many Crossref records carry no
    # abstract at all). Rejecting the whole paid screening call over that cosmetic
    # over-claim would waste it; only genuinely-populated fields count for what follows, so
    # a claim resting on data that doesn't exist still can't satisfy potential_gain below.
    fields=[f for f in fields if str(candidate.get(f) or '').strip()]
    if not fields:raise ValueError('Reading value cites unavailable metadata')
    known=ctx['history_coverage']!='unknown' and any(x['kind']=='baseline' for x in ctx['records'])
    v=value['verdict'];comparison=value['comparison']
    if not known and comparison!='unknown':raise ValueError('Unknown baseline/history cannot establish novelty or duplication')
    # A non-paper or off-topic candidate may also get comparison='fully_covered' (nothing
    # further to learn), reported as not_relevant rather than no_additional_value.
    if comparison=='fully_covered' and v not in {'no_additional_value','not_relevant'}:raise ValueError('Fully covered contribution cannot enter reading')
    if v=='potential_gain':
        if comparison not in {'additional_contribution','method_known_other_contribution'} or not kinds or not refs or 'abstract' not in fields:
            raise ValueError('Potential reading gain needs abstract basis, recorded comparison and a named additional contribution')
        if comparison=='method_known_other_contribution' and not (set(kinds)-{'method'}):raise ValueError('Known method requires another contribution to justify reading')
    if v=='no_additional_value':
        # A known method offering a different, currently unneeded contribution (e.g. a
        # different axis or a different modeling approach) is as valid a "skip reading"
        # reason as a fully-covered duplicate; only an unverified/unknown comparison or a
        # claimed-but-contradicted additional_contribution cannot justify stopping here.
        allowed_comparisons={'fully_covered','method_known_other_contribution'}
        from .source_policy import candidate_gate
        if not candidate_gate(candidate)['eligible_for_inspection']:
            # A policy-ineligible candidate (e.g. non-peer-reviewed posted-content, no
            # abstract) can never be read to establish a real overlap; comparison is
            # genuinely unknown here, not a value judgment the model is dodging.
            allowed_comparisons=allowed_comparisons|{'unknown'}
        if comparison not in allowed_comparisons or not refs:raise ValueError('No-additional-value needs a documented overlap, not missing history')
        if action=='inspect_now':raise ValueError('No additional value: stop before acquisition or paid reading')
    # relevance ('unrelated'/'unknown'/'direct'/'mechanism'/'analogy') is a topical-role
    # classification, independent of this reading-value verdict: a candidate can share a
    # mechanism yet still lack the evidence (e.g. no abstract) for a reading-value judgment
    # above not_relevant. Only the resulting action is constrained here.
    if v=='not_relevant' and action!='reject':raise ValueError('Not-relevant reading value must be rejected')
    if action=='inspect_now' and v not in {'potential_gain','needs_brief_check'}:raise ValueError('Inspection needs potential gain or bounded confirmation')
    if relevance in {'unrelated','unknown'} and v=='potential_gain':raise ValueError('Unknown relevance cannot establish potential gain')

def reading_scope(value):
    brief=value['verdict']=='needs_brief_check'
    return {'mode':'brief_check' if brief else 'focused_read',
      'goal':value['check_question'],'stop_if':value['stop_if'],
      'max_initial_pages':1 if brief else None,'max_initial_text_chars':6000 if brief else None,
      'automatic_deep_reading':False,'adoption_eligible':False,
      'note':'Handoff instruction only; no semantic reading or experiment authorization is performed here'}
