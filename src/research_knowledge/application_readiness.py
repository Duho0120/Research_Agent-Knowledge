"""Domain-neutral source/local condition gaps and optional component-quality checks.

Evidence linkage and numeric comparisons are checked locally. Source-condition
meaning and the suitability of chosen thresholds still need review.
"""
from pathlib import Path
from copy import deepcopy
from decimal import Decimal
import json
from .store import uid,now,digest,dump
from .insights import require_text,exact_basis,signature
from .experiment_plans import seal,record

MODES={'single_change','component_combination'}
STATUSES={'matched','adapted','unknown','unmet'}


def numeric(v):
    if isinstance(v,bool) or not isinstance(v,(int,float)) or not Decimal(str(v)).is_finite():
        raise ValueError('Finite measured number required')
    return Decimal(str(v))


def pointer(value,path):
    if path=='':return value
    if not isinstance(path,str) or not path.startswith('/'):raise ValueError('Explicit JSON pointer required')
    for part in path[1:].split('/'):
        part=part.replace('~1','/').replace('~0','~')
        try:value=value[int(part)] if isinstance(value,list) else value[part]
        except (KeyError,IndexError,TypeError,ValueError):raise ValueError('Artifact JSON pointer does not exist') from None
    return value


def read_ref(ref):
    require_text(ref,('path',))
    p=Path(ref['path']).resolve()
    try:raw=p.read_bytes()
    except OSError:raise ValueError('Readiness measurement artifact missing or unreadable') from None
    return {'path':str(p),'pointer':ref.get('pointer',''),'sha256':digest(raw),
            'value':pointer(json.loads(raw),ref.get('pointer',''))}


def quality_check(spec,conditions):
    if spec is None:return {'status':'needs_component_diagnostics','reason':'No comparable component-quality measurements supplied','proofs':[]}
    require_text(spec,('baseline_id','metric','direction'))
    if spec['direction'] not in {'min','max'}:raise ValueError('Explicit metric direction required')
    tolerance=numeric(spec['max_regression'])
    if tolerance<0:raise ValueError('Nonnegative task-specific quality tolerance required')
    rows=spec['measurements']
    if not isinstance(rows,list) or len(rows)<2 or len({x['id'] for x in rows})!=len(rows):
        raise ValueError('Baseline and at least one distinct component measurement required')
    proofs=[];values={};contexts=[]
    for row in rows:
        require_text(row,('id',))
        metric=read_ref(row['metric_ref']);context=read_ref(row['context_ref']);proofs += [metric,context]
        ctx=context['value']
        if not isinstance(ctx,dict):raise ValueError('Explicit comparable measurement context required')
        require_text(ctx,('data_revision','evaluation_revision','features_revision','target','metric','evaluation_role'))
        if ctx['evaluation_role'] not in {'training_internal_validation','development'}:
            raise ValueError('Training-fit errors or confirmation outcomes cannot qualify component readiness')
        if ctx['metric']!=spec['metric'] or ctx['data_revision']!=conditions['data_revision']:
            raise ValueError('Component metric or data differs from this application')
        contexts.append(ctx);values[row['id']]=numeric(metric['value'])
    if any(c!=contexts[0] for c in contexts):raise ValueError('Component scores must share evaluation, target, data and feature conditions')
    if spec['baseline_id'] not in values:raise ValueError('Measured baseline missing')
    base=values[spec['baseline_id']];sign=1 if spec['direction']=='max' else -1
    gains={k:(v-base)*sign for k,v in values.items() if k!=spec['baseline_id']}
    failed=[k for k,v in gains.items() if v < -tolerance]
    return {'status':'needs_component_diagnostics' if failed else 'quality_qualified',
        'reason':'Some components fail the declared validation-quality tolerance' if failed else 'Declared validation-quality tolerance passes; combination gain remains unmeasured',
        'baseline_id':spec['baseline_id'],'metric':spec['metric'],'direction':spec['direction'],
        'max_regression':float(tolerance),'component_gains':{k:float(v) for k,v in gains.items()},'failed_components':failed,
        'measurement_context':contexts[0],'proofs':proofs,'combination_benefit_established':False}


def create(store,*,project_id,experiment_mode,conditions,condition_map,quality=None,comparison=None):
    require_text({'project_id':project_id},('project_id',))
    if experiment_mode not in MODES:raise ValueError('Explicit experiment mode required; do not infer it from domain keywords')
    require_text(conditions,('data_revision','evaluation_revision','baseline_revision','fixed_protocol'))
    if not isinstance(condition_map,list) or not condition_map or len({x['id'] for x in condition_map})!=len(condition_map):
        raise ValueError('Distinct source/local condition rows required')
    rows=[];proofs=[];evidence_revisions={}
    for item in condition_map:
        require_text(item,('id','source_condition','local_condition','reason','next_action'))
        if item['status'] not in STATUSES:raise ValueError('Unknown source/local condition status')
        cite=item['citation'];e=store.get('evidence',cite['evidence_id']);exact_basis(cite,{e['id']:e})
        if e.get('superseded'):raise ValueError('Condition source is superseded')
        evidence_revisions[e['id']]=signature(e)
        row=deepcopy(item)
        if item['status'] in {'matched','adapted'}:
            proof=read_ref(item['local_ref']);proofs.append(proof)
            if signature(proof['value'])!=signature(item['expected_local_value']):raise ValueError('Local condition does not match its cited artifact')
            row['local_proof']=proof
        rows.append(row)
    unresolved=[x['id'] for x in rows if x['status'] in {'unknown','unmet'}]
    q=quality_check(quality,conditions) if experiment_mode=='component_combination' else None
    if experiment_mode=='single_change' and quality is not None:raise ValueError('Component-quality rules apply only to explicitly declared combination experiments')
    checks=('baseline_alone','components_alone','mixture_vs_best_component','same_evaluation','no_confirmation_tuning')
    if experiment_mode=='component_combination':
        if not isinstance(comparison,dict) or set(comparison)!=set(checks) or any(v is not True for v in comparison.values()):
            raise ValueError('Combination comparison must include all individual models and best-component comparison')
    route='ready_for_application' if not unresolved and (q is None or q['status']=='quality_qualified') else 'needs_preflight_diagnostics'
    result=seal(store,'application_readiness',{'id':uid('AR'),'created_at':now(),'project_id':project_id,
        'experiment_mode':experiment_mode,'conditions':deepcopy(conditions),'condition_map':rows,'unresolved_conditions':unresolved,
        'quality_input':deepcopy(quality),'quality':q,'comparison':deepcopy(comparison),'route':route,
        'local_proofs':proofs+(q['proofs'] if q else []),'evidence_revisions':evidence_revisions,
        'verification':'exact_source_links_artifact_values_and_numeric_rules_not_semantic_or_causal_proof',
        'execution_authority':False,'source_replication_established':False})
    from .round_memory import bind_knowledge,index_project
    bind_knowledge(store,project_id,'application_readiness',result['id']);index_project(store,project_id)
    return result



def checked(store,key,*,project_id=None,conditions=None,experiment_mode=None):
    r=record(store,'application_readiness',key)
    if project_id is not None and r['project_id']!=project_id:raise ValueError('Readiness belongs to another project')
    if conditions is not None and r['conditions']!=conditions:raise ValueError('Application conditions changed; prepare new readiness')
    if experiment_mode is not None and r['experiment_mode']!=experiment_mode:raise ValueError('Readiness mode differs')
    for eid,rev in r['evidence_revisions'].items():
        e=store.get('evidence',eid)
        if e.get('superseded') or signature(e)!=rev:raise ValueError('Readiness paper evidence changed')
    for p in r['local_proofs']:
        if read_ref(p)!=p:raise ValueError('Readiness measurement artifact changed')
    return r


def gate(store,key,*,stage,project_id=None,conditions=None,experiment_mode=None):
    r=checked(store,key,project_id=project_id,conditions=conditions,experiment_mode=experiment_mode)
    if stage not in {'diagnostic','application'}:raise ValueError('Explicit diagnostic/application stage required')
    if stage=='application' and r['route']!='ready_for_application':
        raise ValueError('Application needs prerequisite diagnostics; do not combine unqualified components')
    return r


def assess_combination(*,component_metrics,baseline_id,mixture_value,direction,min_gain,guardrails_passed):
    if not isinstance(component_metrics,dict) or len(component_metrics)<2 or baseline_id not in component_metrics:
        raise ValueError('Baseline and all standalone component metrics required')
    if direction not in {'min','max'} or not isinstance(guardrails_passed,bool):raise ValueError('Explicit direction and guardrail result required')
    threshold=numeric(min_gain)
    if threshold<=0:raise ValueError('Positive declared gain threshold required')
    values={k:numeric(v) for k,v in component_metrics.items()};mixed=numeric(mixture_value)
    best=min(values,key=values.get) if direction=='min' else max(values,key=values.get)
    sign=1 if direction=='max' else -1
    gain_baseline=(mixed-values[baseline_id])*sign;gain_best=(mixed-values[best])*sign
    if not guardrails_passed:status='guardrail_failed'
    elif gain_best>=threshold:status='combination_gain_candidate'
    elif gain_baseline>=threshold:status='baseline_gain_only_no_combination_advantage'
    else:status='no_combination_gain'
    return {'status':status,'gain_vs_baseline':float(gain_baseline),'gain_vs_best_component':float(gain_best),
        'best_component':best,'combination_benefit_established':False,
        'interpretation':'A single reported comparison is not replication or causal proof; separate useful learner change from mixture advantage.'}


# The stored legacy mode name denotes predictive-model ensembles, not every
# scientific use of the word "combination". Other single-element experiments
# use the source/local condition map without standalone-model quality checks.
MODE_SCOPE={'single_change':'one declared experimental element',
            'component_combination':'predictive_model_ensemble_only'}

INSTRUCTIONS=('Map each material source condition to the supplied experiment conditions and recorded evidence; distinguish matched, adapted, unknown and unmet. '
 'Use only task-declared methods, metric directions, controls and evaluation conditions. Do not import another task or modality. '
 'Missing local evidence remains unknown. A source setting is not automatically a local optimum. '
 'Readiness never grants execution or external-call permission.')

ENSEMBLE_INSTRUCTIONS=(' These additional checks apply only to the explicitly declared predictive-model ensemble mode component_combination, not material mixtures or arbitrary pipeline compositions. '
 'Inspect comparable standalone validation quality under the supplied task-specific tolerance; missing or unqualified quality calls for a bounded diagnostic or a held application. '
 'Compare baseline alone, every component alone and mixture against the best standalone. A better component alone does not prove a combination benefit. '
 'Complementarity remains a testable hypothesis. A weaker standalone component can still help a mixture; the declared quality tolerance is a review policy, not a universal theorem. '
 'Do not invent universal quality or correlation cutoffs.')


def instructions_for(mode=None):
    if mode is not None and mode not in MODES:
        raise ValueError('Unknown explicit readiness mode')
    return INSTRUCTIONS+(ENSEMBLE_INSTRUCTIONS if mode=='component_combination' else '')
