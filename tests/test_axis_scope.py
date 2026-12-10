from copy import deepcopy
import json
import pytest
from research_knowledge import axis_scope as ax
from research_knowledge.store import Store
from research_knowledge.round_memory import search_memory
from research_knowledge.wiki import export_wiki


def spec(project='generic',mode='support_current_axis'):
    return {'project_id':project,'experiment_id':'exp','experiment_revision':'rev1','baseline_revision':'base1','provenance':'synthetic://explicit-snapshot',
      'current_axis':{'id':'learner-fit','label':'Component training quality','rationale':'Synthetic unresolved fit question'},'search_mode':mode,
      'elements':[{'id':'learner','description':'One learner configuration','value':{'capacity':3}},
         {'id':'features','description':'Feature representation','value':['a','b']},
         {'id':'evaluation','description':'Fixed evaluation protocol','value':'split-v1'}],
      'allowed_targets':['learner'] if mode=='support_current_axis' else [],
      'fixed_elements':['features','evaluation'] if mode=='support_current_axis' else ['learner','features','evaluation']}


def change():return {'target_element':'learner','reason':'One explicit hypothesis','proposed_state':{'learner':{'capacity':5},'features':['a','b'],'evaluation':'split-v1'}}


def transition(store,scope,e):
    return ax.propose_transition(store,scope['id'],new_axis={'id':'representation','label':'Feature representation','rationale':'Alternative hypothesis, no proven benefit'},
      allowed_targets=['features'],fixed_elements=['learner','evaluation'],reason='Synthetic paper/observation suggests another direction',
      evidence=[{'kind':'evidence','id':e['id'],'quote':e['text']}],expected_benefit='Unmeasured possibility',risks='May not transfer',comparison='Same learner and evaluation, one representation change')


@pytest.mark.parametrize('project',['forecasting','image-segmentation','protein-folding','text-retrieval'])
def test_explicit_scope_is_domain_neutral(store,project):
    r=ax.register(store,spec=spec(project));d=ax.validate_change(ax.checked(store,r['id']),change())
    assert d['target_element']=='learner' and d['fixed_element_ids']==['features','evaluation']
    assert not d['execution_authority']


@pytest.mark.parametrize('mutation',['two_changes','fixed_target','missing_element','extra_element','no_change'])
def test_scope_drift_is_blocked(store,mutation):
    r=ax.register(store,spec=spec());c=change()
    if mutation=='two_changes':c['proposed_state']['features']=['new']
    if mutation=='fixed_target':c['target_element']='features'
    if mutation=='missing_element':c['proposed_state'].pop('evaluation')
    if mutation=='extra_element':c['proposed_state']['hidden_change']=True
    if mutation=='no_change':c['proposed_state']['learner']={'capacity':3}
    with pytest.raises(ValueError):ax.validate_change(r,c)


def test_search_relation_keeps_cross_domain_mechanisms_but_not_axis_switches(store):
    r=ax.register(store,spec=spec())
    ax.query_target(r,'learner')
    ax.candidate_relation(r,{'decision':'inspect_now','target_element':'learner','axis_relation':'supports_current_axis',
       'axis_reason':'A mechanism from another field addresses the same allowed element'})
    ax.candidate_relation(r,{'decision':'register_only','target_element':'features','axis_relation':'axis_transition_candidate','axis_reason':'Different axis, defer review'})
    with pytest.raises(ValueError):ax.candidate_relation(r,{'decision':'inspect_now','target_element':'features','axis_relation':'axis_transition_candidate','axis_reason':'Do not auto-switch'})


def test_axis_review_mode_cannot_authorize_application(store):
    r=ax.register(store,spec=spec(mode='review_current_axis'))
    ax.query_target(r,'features')
    with pytest.raises(ValueError,match='Axis-review'):ax.validate_change(r,change())


def test_new_snapshot_invalidates_old_scope_and_requires_correct_parent(store):
    r=ax.register(store,spec=spec());new=spec();new['experiment_revision']='rev2'
    with pytest.raises(ValueError):ax.register(store,spec=new)
    after=ax.register(store,spec=new,parent_scope_id=r['id'])
    with pytest.raises(ValueError,match='no longer current'):ax.checked(store,r['id'])
    assert ax.checked(store,after['id'])['spec']['experiment_revision']=='rev2'


def test_transition_proposal_and_approval_do_not_automatically_activate(store,seeded,tmp_path):
    p,e,req=seeded;r=ax.register(store,spec=spec());t=transition(store,r,e)
    assert ax.active(store,'generic','exp')['scope_id']==r['id']
    new=spec();new.update(current_axis=t['new_axis'],allowed_targets=t['allowed_targets'],fixed_elements=t['fixed_elements'])
    with pytest.raises(ValueError):ax.register(store,spec=new,parent_scope_id=r['id'])
    with pytest.raises(ValueError):ax.register(store,spec=new,parent_scope_id=r['id'],transition_id=t['id'])
    approved=ax.review_transition(store,t['id'],decision='approve',note='Explicit synthetic user review only')
    assert approved['status']=='approved' and not approved['execution_authority']
    assert ax.active(store,'generic','exp')['scope_id']==r['id']
    activated=ax.register(store,spec=new,parent_scope_id=r['id'],transition_id=t['id'])
    assert ax.checked(store,activated['id'])['spec']['current_axis']['id']=='representation'
    assert store.get('axis_transition',t['id'])['used_scope_id']==activated['id']
    cards=search_memory(store,'generic','representation')
    assert any(c['source_kind']=='axis_transition' for c in cards)
    export_wiki(store,tmp_path/'vault')
    assert (tmp_path/'vault/axis_transitions'/(t['id']+'.md')).exists()


@pytest.mark.parametrize('decision',['hold','reject'])
def test_held_or_rejected_transition_never_switches_axis(store,seeded,decision):
    p,e,req=seeded;r=ax.register(store,spec=spec());t=transition(store,r,e)
    ax.review_transition(store,t['id'],decision=decision,note='Synthetic explicit decision')
    new=spec();new.update(current_axis=t['new_axis'],allowed_targets=t['allowed_targets'],fixed_elements=t['fixed_elements'])
    with pytest.raises(ValueError):ax.register(store,spec=new,parent_scope_id=r['id'],transition_id=t['id'])
    assert ax.active(store,'generic','exp')['scope_id']==r['id']


def test_changed_evidence_blocks_approved_transition_activation(store,seeded):
    p,e,req=seeded;r=ax.register(store,spec=spec());t=transition(store,r,e)
    ax.review_transition(store,t['id'],decision='approve',note='Synthetic review')
    e['text']+=' changed';store.put('evidence',e)
    new=spec();new.update(current_axis=t['new_axis'],allowed_targets=t['allowed_targets'],fixed_elements=t['fixed_elements'])
    with pytest.raises(ValueError,match='evidence changed'):ax.register(store,spec=new,parent_scope_id=r['id'],transition_id=t['id'])


def test_changed_baseline_does_not_piggyback_on_transition(store,seeded):
    p,e,req=seeded;r=ax.register(store,spec=spec());t=transition(store,r,e)
    ax.review_transition(store,t['id'],decision='approve',note='Synthetic review')
    new=spec();new.update(current_axis=t['new_axis'],allowed_targets=t['allowed_targets'],fixed_elements=t['fixed_elements'],baseline_revision='different')
    with pytest.raises(ValueError,match='baseline'):ax.register(store,spec=new,parent_scope_id=r['id'],transition_id=t['id'])


def test_missing_axis_blocks_search_before_calls(tmp_path):
    from test_search_workflow import assessment
    from research_knowledge import search_workflow as sw
    s=Store(tmp_path/'store')
    with pytest.raises(ValueError,match='axis scope'):sw.prepare(s,assessment(),operation_id='op',origin='user',intent='Synthetic scope')
    assert not s.all('task') and not s.all('usage')


def test_changed_axis_blocks_search_before_model_or_network(tmp_path):
    from test_search_workflow import setup
    from research_knowledge import search_workflow as sw
    s,w,model,provider=setup(tmp_path)
    packet=s.get('search_query_packet',w['packet_id']);old=packet['axis_scope'];new=deepcopy(old['spec']);new['experiment_revision']='changed'
    ax.register(s,spec=new,parent_scope_id=old['id'])
    with pytest.raises(ValueError):sw.generate_queries(s,w['id'],provider=provider)
    assert model.calls==0 and not s.all('discovery')


def test_invalid_query_target_is_quarantined(tmp_path):
    from test_search_workflow import setup
    from research_knowledge import search_workflow as sw
    s,w,model,provider=setup(tmp_path);original=model.json_call
    def bad(**kwargs):
        out,usage=original(**kwargs);out['queries'][0]['target_element']='fixed-or-invented-element';return out,usage
    model.json_call=bad
    result=sw.generate_queries(s,w['id'],provider=provider)
    assert result['status']=='query_generation_failed' and not s.all('discovery')


def test_experiment_proposal_needs_exact_single_target(store):
    from test_exploration import reviewed,family
    # Actual source and review fixture setup reused explicitly, no real model call.
    from test_synthesis import corpus
    from conftest import seeded,qualify_fixture_source
    from research_knowledge.synthesis import synthesize,review_synthesis
    from test_synthesis import Model
    from research_knowledge import exploration as ex
    seed=seeded.__wrapped__(store,{'experiment_id':'x','question':'baseline accuracy','objective':'fixture','validation':'fixed'})
    c,req,specs=corpus.__wrapped__(store,seed);qualify_fixture_source(store,specs[1]['paper_id'])
    draft=synthesize(store,c['id'],request_id=req['id'],provider=Model())
    done=review_synthesis(store,draft['id'],request_id=req['id'],provider=Model());f=family(store,done)
    with pytest.raises(ValueError,match='Explicit target'):ex.propose_attempt(store,f['id'],change='Unscoped prose',hypothesis='Fixture',reason='Fixture')
    with pytest.raises(ValueError):ex.propose_attempt(store,f['id'],change='Two elements',hypothesis='Fixture',reason='Fixture',
        change_spec={'target_element':'candidate','reason':'Fixture','proposed_state':{'candidate':'new','data':'changed'}})
    assert not store.get(ex.KIND,f['id'])['attempts']


def test_plan_scope_cannot_change_a_fixed_element(store,seeded):
    from test_experiment_plans import setup
    from research_knowledge import experiment_plans as ep
    from conftest import explicit_axis_scope
    p,e=setup(store,seeded)
    axis=explicit_axis_scope(store,p['project_id'],experiment_id=p['experiment_id'])
    with pytest.raises(ValueError):ep.prepare_packet(store,p['bundle_id'],observations=p['observations'],proposal_options=p['proposal_options'],axis_scope_id=axis['id'],
        change_spec={'target_element':'candidate','reason':'Fixture','proposed_state':{'candidate':'new','data':'changed'}})
