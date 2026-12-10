from copy import deepcopy
import json
import pytest
from research_knowledge import experiment_plans as ep
from research_knowledge.insights import prepare_insight
from research_knowledge.approval import decide


def setup(store,seeded,metric='custom_metric'):
 p,e,_=seeded
 context={'project_id':'arbitrary-project','round_id':'r','experiment_id':'plan-case','question':'Assess paper applicability and an observation-based controlled plan',
  'objective':'Improve supplied objective','problem':'Missing a control','constraints':['No execution'],'experiment_spec':{'metric':metric}}
 b=prepare_insight(store,paper_id=p['id'],context=context,evidence_ids=[e['id']])
 packet=ep.prepare_packet(store,b['id'],observations=[{'id':'O1','statement':'Existing comparison lacks control','provenance':'synthetic://record','verification':'synthetic fixture'}],
  proposal_options=[{'id':'P1','description':'Add a control','origin':'author_proposal_not_evidence'}])
 return packet,e


def output(p,e):
 from conftest import fixture_trial_value
 cite={'evidence_id':e['id'],'quote':e['text']}
 return {'trial_value_assessment':fixture_trial_value(e),'paper_assessment':{'decision':'no_direct_transfer','why':'Different source assumptions','citations':[cite],'missing_conditions':['Current task does not meet source assumptions']},
  'experiment_plan':{'decision':'propose','motivation':'observations','paper_role':'applicability_guard',
   'objective':'Test the missing control','proposed_change':'Compare supplied baseline to one controlled candidate','comparison':'Same samples, same setup',
   'metric':p['declared_metric'],'metric_direction':'as declared by experiment','success_rule':'Predeclare the criterion before testing','reject_rule':'No defensible paired gain',
   'baseline_option':'Keep baseline','simpler_option':'Inspect existing errors','no_change_option':'Continue existing experiment',
   'expected_benefit':'Unknown until measured','fixed_conditions':['Same dataset and split'],'missing_prerequisites':['Freeze dataset and threshold'],
   'unmeasured_effects':['Actual improvement unknown'],'paper_citations':[cite],'observation_uses':[{'observation_id':'O1','reason':'Missing control motivates comparison'}]},
  'unreviewed_scope':'Other source sections and actual effects not reviewed'}


class Fake:
 model='test-model';last_usage={};last_metadata={}
 def __init__(self,mutation=None):self.calls=[];self.mutation=mutation
 def json_call(self,**kw):
  self.calls.append(kw);payload=json.loads(kw['content'][0]['text']);e=payload['paper_evidence'][0]
  if kw['name']=='experiment_plan_generation':
   p={'declared_metric':payload['experiment_context']['experiment_spec']['metric']};o=output(p,e)
  else:
   o={'verdict':'keep','reason':'Discussion candidate with unresolved execution prerequisites','paper_decision_valid':True,'trial_value_valid':True,'issues':[{'severity':'scope','description':'No actual benefit measured'}],
    'citations':[{'evidence_id':e['id'],'quote':e['text']}],'observation_uses':[{'observation_id':'O1','reason':'Needs control'}],
    'recommendations':['Freeze conditions before execution'],'missing_prerequisites':['Dataset/threshold not frozen'],'unreviewed_scope':'No experiment executed'}
  if self.mutation:self.mutation(o)
  from conftest import fixture_wire_citations
  return fixture_wire_citations(o,payload),{'input_tokens':100,'output_tokens':50,'total_tokens':150}


def approved(store,key,kind):
 r=ep.request_plan(store,key,kind=kind,model='test-model')
 decide(store,r['id'],approve=True,note='Fixture approval for fake provider only');return r


def test_no_direct_paper_transfer_can_coexist_with_observation_based_plan_and_independent_review(store,seeded):
 p,e=setup(store,seeded);r=approved(store,p['id'],'experiment_plan_packet');fake=Fake()
 draft=ep.run_plan(store,p['id'],request_id=r['id'],provider=fake)
 assert draft['status']=='draft_for_independent_review' and draft['output']['paper_assessment']['decision']=='no_direct_transfer'
 rp=ep.review_packet(store,draft['id']);r2=approved(store,rp['id'],'experiment_plan_review_packet')
 review=ep.run_plan(store,rp['id'],request_id=r2['id'],provider=fake)
 assert review['status']=='completed_discussion_review' and review['output']['verdict']=='keep'
 assert not review['execution_authority'] and not draft['execution_authority'] and len(fake.calls)==2
 assert json.loads(fake.calls[1]['content'][0]['text'])['draft']==draft['output']
 assert not store.all('execution_approval') and not store.all('audit_result')


@pytest.mark.parametrize('metric',['RMSLE','night_recall','nDCG','capacity_retention'])
def test_metric_is_supplied_by_the_experiment_not_injected(store,seeded,metric):
 p,e=setup(store,seeded,metric);o=output(p,e);ep.validate_plan(o,p,{e['id']:e})
 o['experiment_plan']['metric']='another_metric'
 with pytest.raises(ValueError,match='metric'):ep.validate_plan(o,p,{e['id']:e})


@pytest.mark.parametrize('mutation',['paper_misattribution','unknown_observation','quote','missing_control','unmeasured'])
def test_plan_source_and_design_invariants(store,seeded,mutation):
 p,e=setup(store,seeded);o=output(p,e)
 if mutation=='paper_misattribution':o['experiment_plan'].update(motivation='paper',paper_role='method_source')
 if mutation=='unknown_observation':o['experiment_plan']['observation_uses'][0]['observation_id']='missing'
 if mutation=='quote':o['paper_assessment']['citations'][0]['quote']='A fabricated source statement that does not exist'
 if mutation=='missing_control':o['experiment_plan']['fixed_conditions']=[]
 if mutation=='unmeasured':o['experiment_plan']['unmeasured_effects']=[]
 with pytest.raises(ValueError):ep.validate_plan(o,p,{e['id']:e})


def test_pending_permission_prevents_provider_dispatch(store,seeded):
 p,e=setup(store,seeded);r=ep.request_plan(store,p['id'],kind='experiment_plan_packet',model='test-model');fake=Fake()
 with pytest.raises(PermissionError):ep.run_plan(store,p['id'],request_id=r['id'],provider=fake)
 assert not fake.calls and not store.all('usage')


def test_invalid_generation_is_quarantined_and_cannot_be_reviewed(store,seeded):
 p,e=setup(store,seeded);r=approved(store,p['id'],'experiment_plan_packet')
 draft=ep.run_plan(store,p['id'],request_id=r['id'],provider=Fake(lambda o:o['experiment_plan'].update(motivation='paper',paper_role='method_source')))
 assert draft['status']=='generation_failed' and store.all('provider_output')
 with pytest.raises(ValueError):ep.review_packet(store,draft['id'])
 assert store.get('request',r['id'])['usage']['calls']==1


def test_review_cannot_keep_with_blocking_issues(store,seeded):
 p,e=setup(store,seeded);o=Fake().json_call(instructions='',content=[{'text':json.dumps({'paper_evidence':[e]})}],name='review')[0]
 o['issues']=[{'severity':'blocking','description':'Unsupported premise'}]
 with pytest.raises(ValueError):ep.validate_review(o,p,{e['id']:e})


def test_draft_and_source_edits_block_review(store,seeded):
 p,e=setup(store,seeded);r=approved(store,p['id'],'experiment_plan_packet');d=ep.run_plan(store,p['id'],request_id=r['id'],provider=Fake())
 rp=ep.review_packet(store,d['id']);d['output']['experiment_plan']['comparison']='Changed';store.put('experiment_plan',d)
 with pytest.raises(ValueError):ep.check_review_packet(store,rp['id'])
