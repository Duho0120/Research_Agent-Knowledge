"""Separate source applicability from whether an experiment is worth running."""
from .contracts import obj,array,STRING,STRINGS
from .insights import require_text,exact_basis

CHECKS=('addresses_current_problem','adds_new_information','compares_baseline_and_simpler','addresses_prior_attempts',
        'feasible_within_constraints','defines_success_and_stop')
SCHEMA=obj({'decision':{'type':'string','enum':['worth_testing','needs_more_evidence','not_worth_testing']},
 'checks':obj({k:{'type':'boolean'} for k in CHECKS}),
 **{k:STRING for k in ('problem_connection','information_gain','baseline_and_simpler','prior_attempts','cost_and_feasibility','risks_and_counterevidence','success_and_stop','reason')},
 'blocking_reasons':STRINGS,'citations':dict(array(obj({'evidence_id':STRING,'quote':STRING})),minItems=1,maxItems=4),
 'observation_uses':dict(array(obj({'observation_id':STRING,'reason':STRING})),minItems=1,maxItems=4)})

def validate(value,packet,lookup):
 require_text(value,('problem_connection','information_gain','baseline_and_simpler','prior_attempts','cost_and_feasibility','risks_and_counterevidence','success_and_stop','reason'))
 if value['decision'] not in {'worth_testing','needs_more_evidence','not_worth_testing'}:raise ValueError('Unknown trial-value decision')
 if set(value['checks'])!=set(CHECKS) or any(type(v)!=bool for v in value['checks'].values()):raise ValueError('Explicit domain-neutral trial-value checks required')
 if not isinstance(value['blocking_reasons'],list) or any(not isinstance(s,str) or not s.strip() for s in value['blocking_reasons']):raise ValueError('Explicit trial-value blockers required')
 if value['decision']=='worth_testing' and (not all(value['checks'].values()) or value['blocking_reasons']):raise ValueError('Worth testing conflicts with failed checks or blockers')
 if value['decision']=='needs_more_evidence' and not value['blocking_reasons']:raise ValueError('Name evidence missing for trial-value judgment')
 if not 1<=len(value['citations'])<=4:raise ValueError('Trial value needs source citations')
 for c in value['citations']:exact_basis(c,lookup)
 ids={o['id'] for o in packet['observations']};uses=value['observation_uses']
 if not 1<=len(uses)<=4 or len({r['observation_id'] for r in uses})!=len(uses):raise ValueError('Trial value needs distinct history references')
 for row in uses:
  require_text(row,('observation_id','reason'))
  if row['observation_id'] not in ids:raise ValueError('Trial value cites unknown experiment history')

INSTRUCTIONS=('Evaluate trial_value_assessment SEPARATELY from paper_assessment, before deciding experiment_plan. '
 'A real paper and applicable method are not sufficient to justify a trial. Assess current bottleneck, expected information gain, existing baseline and simpler/no-change alternatives, '
 'prior attempts/failures, available data/compute/budget/permissions, risks/counterevidence, informative comparison and stopping/rejection criteria. '
 'Assess strength of source comparisons, possible leakage and contradictory or weak results; publication status or venue prestige alone does not establish trial value. '
 'Unknown history is unknown, never proof the idea is new. Repeating an unchanged failed trial adds no information. '
 'Novel hypotheses do not need proven future improvement; distinguish an informative test of an uncertainty from already demonstrated benefit. '
 'Normal separate execution approval may remain pending for a discussion candidate; do not conflate trial value with granting execution permission. Explicit user scope prohibitions still constrain feasibility. '
 'Use needs_more_evidence for material unknowns, not_worth_testing for uninformative or dominated trials. Do not invent costs, thresholds, prior runs or topic-specific rules. '
 'worth_testing is a source-linked MODEL judgment, never measured gain, user approval or execution authority.')
