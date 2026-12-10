"""Local quarantine for completed provider output; never indexed, exported or approved."""
from copy import deepcopy
from .store import now

# Only locally authored invariant messages become diagnostic codes. Unknown errors
# are type-only; arbitrary HTTP messages may contain sensitive material.
REASONS = {
    'No additional value: stop before acquisition or paid reading': 'reading_value_duplicate_selected',
    'Fully covered contribution cannot enter reading': 'reading_value_covered_as_gain',
    'Unknown baseline/history cannot establish novelty or duplication': 'reading_value_unknown_history_claim',
    'Potential reading gain needs abstract basis, recorded comparison and a named additional contribution': 'reading_value_gain_unsupported',
    'Known method requires another contribution to justify reading': 'reading_value_known_method_only',
    'Reading value cites unavailable metadata': 'reading_value_metadata_missing',
    'Reading value cites unknown or duplicate context records': 'reading_value_context_reference_invalid',
    'Metadata does not establish verified contribution': 'reading_value_unread_claim_verified',
    'Not-relevant reading value must be rejected': 'reading_value_not_relevant_not_rejected',

    'Citation must select a source span': 'citation_span_selection_required',
    'Citation span and evidence differ': 'citation_span_evidence_mismatch',
    'Citation source changed': 'citation_span_source_changed',
    'Source type does not support this wiki claim kind': 'wiki_claim_source_kind_mismatch',
    'An exact contiguous source quote is required; image interpretation alone is not a checked quotation': 'exact_source_quote_required',
    'At most three typed followups required': 'followup_limit_exceeded',
    'No transfer or insufficient evidence must not create usable ideas': 'insight_status_ideas_conflict',
    'Zero to three distinct ideas required': 'idea_count_invalid',
    'Validation input exceeds approved byte limit; no truncation or call': 'local_input_byte_limit',
    'Claim quote is not found in the cited evidence': 'claim_quote_not_in_source',
    'Claim needs a selected evidence ID and a nontrivial exact quote': 'claim_source_or_quote_missing',
    'Claim text required': 'claim_text_missing',
    'Hypothesis must reference quote-checked claim evidence': 'hypothesis_source_not_claim_supported',
    'Phase one proposes at most one controlled hypothesis': 'too_many_hypotheses',
    'Visual observation must cite an attached image': 'visual_source_not_attached',
    'Paper-only scope and conditions required for each paper statement': 'paper_scope_or_conditions_missing',
    'Experiment-specific wording must be separated from paper claims': 'paper_and_application_mixed',
    'Separate application interpretations list required': 'application_list_missing',
    'Application interpretation requires context and uncertainty': 'application_context_or_uncertainty_missing',
    'Application references must come from supplied evidence': 'application_source_not_supplied',
    'Structured paper review required': 'paper_review_missing',
    'Unread or uncertain components must be explicit': 'unreviewed_components_missing',
    'Every original claim must be critically reviewed once': 'critique_claim_coverage_invalid',
    'Critique cites unsupplied evidence': 'critique_source_not_supplied',
    'Critique must cite an exact supporting or conflicting source passage': 'critique_quote_not_in_source',
    'Blocking or unread evidence cannot silently permit a standalone audit': 'critique_conflicting_safety_decision',

    'Current question, baseline, knowledge and prior-attempt context required before search': 'reading_value_context_missing',
    'Explicit history coverage required': 'reading_value_history_coverage_missing',
    'Unresolved experiment questions required': 'reading_value_questions_missing',
    'Explicit known records required; empty means unknown, not untried': 'reading_value_records_missing',
    'Duplicate reading question ID': 'reading_value_duplicate_question_id',
    'Reading questions must include the current experiment question': 'reading_value_question_mismatch',
    'Unknown reading context record kind': 'reading_value_record_kind_invalid',
    'Duplicate reading context record ID': 'reading_value_duplicate_record_id',
    'Explicit incremental reading-value judgment required': 'reading_value_judgment_missing',
    'Reading value cites an unknown current question': 'reading_value_question_reference_invalid',
    'Explicit distinct contribution kinds required': 'reading_value_contribution_kinds_invalid',
    'Unknown metadata basis': 'reading_value_metadata_basis_invalid',
    'No-additional-value needs a documented overlap, not missing history': 'reading_value_no_gain_unsupported',
    'Inspection needs potential gain or bounded confirmation': 'reading_value_inspection_unjustified',
    'Unknown relevance cannot establish potential gain': 'reading_value_relevance_unresolved',

    'Explicit axis search mode required': 'axis_search_mode_missing',
    'Explicit pipeline elements and baseline values required': 'axis_elements_missing',
    'Every element needs an explicit baseline value': 'axis_element_value_missing',
    'Distinct element IDs required': 'axis_element_id_duplicate',
    'Explicit distinct allowed-target and fixed-element lists required': 'axis_target_lists_invalid',
    'Every element must be either changeable or fixed, never both': 'axis_element_role_conflict',
    'Current-axis support needs at least one changeable target': 'axis_no_changeable_target',
    'Axis-review mode cannot authorize application changes': 'axis_review_mode_has_targets',
    'Current parent scope required; do not overwrite newer axis state': 'axis_parent_scope_stale',
    'A transition cannot be reused for an unchanged axis': 'axis_transition_unneeded',
    'Changing the axis requires a separately reviewed transition': 'axis_change_needs_transition',
    'Unchanged unused approved transition required': 'axis_transition_not_usable',
    'New axis or change scope differs from reviewed transition': 'axis_transition_scope_mismatch',
    'Transition base changed': 'axis_transition_base_changed',
    'Transition evidence changed before activation': 'axis_transition_evidence_changed',
    'Transition must not silently change baseline values or experiment revision': 'axis_transition_baseline_mismatch',
    'Initial snapshot cannot claim a nonexistent parent': 'axis_initial_snapshot_has_parent',
    'Axis state changed concurrently': 'axis_state_concurrent_change',
    'Axis snapshot is no longer current; refresh the question and scope': 'axis_snapshot_stale',
    'Query target is outside the current axis scope': 'axis_query_target_out_of_scope',
    'Explicit paper-to-axis relation required': 'axis_relation_missing',
    'Other-axis candidates must be registered for separate review, not read as current-axis adoption': 'axis_relation_mismatch',
    'Axis-review search cannot become an application trial': 'axis_review_cannot_change',
    'Explicit target element and complete proposed state required': 'axis_change_spec_incomplete',
    'Proposed state must include every frozen element exactly once': 'axis_change_state_incomplete',
    'Only the named target element may change; all other elements must remain fixed': 'axis_change_touches_fixed_element',
    'A transition must name a different axis': 'axis_transition_same_axis',
    'Transition needs source-linked observations or paper evidence': 'axis_transition_evidence_missing',
    'Transition evidence superseded': 'axis_transition_evidence_superseded',
    'Transition observation belongs to another project': 'axis_transition_evidence_wrong_project',
    'Unsupported transition evidence kind': 'axis_transition_evidence_kind_invalid',
    'Pending transition and explicit user decision required': 'axis_transition_decision_invalid',
    'Transition evidence changed; review a fresh proposal': 'axis_transition_evidence_changed_at_review',
}


def diagnose(exc, phase):
    import json
    code = 'json_decode_failed' if isinstance(exc, json.JSONDecodeError) else REASONS.get(str(exc), 'unclassified_error')
    return {'phase': phase, 'error_type': type(exc).__name__, 'reason_code': code}


def preserve_candidate(store, call, output):
    return store.put('provider_output', {
        'id': call['id']+'-candidate', 'usage_id':call['id'], 'request_id':call['request_id'],
        'analysis_id':call['analysis_id'], 'created_at':now(),
        'status':'quarantined_unverified', 'format':'parsed_json',
        'content':deepcopy(output), 'planning_eligible':False,
        'warning':'Untrusted model output. Not accepted paper knowledge or execution authority.'})


def preserve_raw(store, call, provider):
    text = getattr(provider, 'last_output_text', None)
    if not isinstance(text, str):
        return None
    return store.put('provider_output', {
        'id':call['id']+'-raw', 'usage_id':call['id'], 'request_id':call['request_id'],
        'analysis_id':call['analysis_id'], 'created_at':now(),
        'status':'quarantined_unverified', 'format':'response_output_text', 'content':text,
        'planning_eligible':False,
        'warning':'Untrusted model output. Local diagnostic artifact only; no indexing or wiki export.'})
