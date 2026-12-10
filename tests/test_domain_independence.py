from copy import deepcopy
import json
from pathlib import Path
import pytest
from research_knowledge.round_memory import query_terms,bind_knowledge,prepare_round_context
from research_knowledge.autoplanning import protocol_identity
from research_knowledge.questioning import prepare_questions
from research_knowledge.need_workflow import prepare_need,assess_need
from research_knowledge.insights import prepare_insight,request_insight


def test_generic_score_and_validation_do_not_inject_benchmark_terms():
    terms=query_terms('검증 점수 월말')
    assert 'validation' in terms and 'score' in terms
    assert not {'rmsle','proxy','tail30_boost2'} & set(terms)
    assert 'rmsle' in query_terms('RMSLE') and 'proxy' in query_terms('proxy')


def test_non_bike_protocols_with_different_designs_have_different_identity():
    base={'purpose':'controlled_comparison','experiment_id':'a','metric':'recall','dataset':'fixture','method':{'augmentation':'none'}}
    other=deepcopy(base);other['method']['augmentation']='low_light'
    assert protocol_identity(base)!=protocol_identity(other)
    other=deepcopy(base);other['experiment_id']='another-round'
    assert protocol_identity(base)==protocol_identity(other)
    other=deepcopy(base);other['metric']='precision'
    assert protocol_identity(base)!=protocol_identity(other)


@pytest.mark.parametrize('name,metric,axis',[('vision','night recall','augmentation'),('text','retrieval recall','retriever'),('materials','capacity retention','additive concentration'),('tabular','MAE','feature set')])
def test_same_need_rule_uses_supplied_domain_metric_and_axis(store,name,metric,axis):
    s={'project_id':name,'round_id':'r','experiment_id':'exp-'+name,'objective':'Improve '+name,'current_axis':axis,'success_criterion':metric,
       'provenance':'synthetic cross-domain fixture','constraints':['No execution'],
       'observations':[{'id':'O','statement':'Current candidate tradeoff is unresolved','status':'reported','source_ref':'fixture://'+name}],
       'gaps':[{'id':'G','kind':'knowledge','unknown':'Reported method and applicability conditions','decision':'Whether to discuss one controlled change',
                'why_now':'Need source conditions','observation_ids':['O'],'alternatives':[],'required_context':[]}]}
    q=prepare_questions(store,s)
    p=prepare_need(store,questions_id=q['id'],question_id='Q-G',snapshot=s,query='unmatchedsource',required_aspects=['method'],aspect_scopes={'method':'paper_content'})
    a=assess_need(store,p['id'],snapshot=s,assessment={'reason':'No current source','unresolved_conditions':[],
        'aspects':[{'aspect':'method','assessment_scope':'paper_content','status':'missing','reason':'No evidence','citations':[]}]})
    assert a['status']=='no_relevant_registered_knowledge'
    serialized=json.dumps(p,ensure_ascii=False)
    assert metric in serialized and axis in serialized
    assert all(x not in serialized for x in ['RMSLE','monthly_proxy','tail30_boost2','NLI'])
    assert not store.all('request') and not store.all('audit_protocol')


def test_project_name_does_not_make_images_mandatory(store,seeded):
    p,e,_=seeded
    for project in ['image-classification','text-retrieval','battery-materials']:
        context={'project_id':project,'round_id':'r','experiment_id':'run','objective':'Task-specific objective','question':'baseline conditions',
                 'problem':'Need applicability conditions','constraints':['Reference only']}
        b=prepare_insight(store,paper_id=p['id'],context=context,evidence_ids=[e['id']])
        r=request_insight(store,b['id'],origin='agent',model='fixture')
        assert not b['visual_evidence_ids'] and r['scope']['max_images']==0


def test_visual_attachment_depends_on_evidence_not_text_project_name(store,seeded):
    from PIL import Image
    p,e,_=seeded;Image.new('RGB',(8,8)).save(store.root/'fixture.png');e['asset']='fixture.png';store.put('evidence',e)
    context={'project_id':'text-retrieval','round_id':'r','experiment_id':'run','objective':'Task objective','question':'baseline conditions','problem':'Need source diagram','constraints':['Reference only']}
    b=prepare_insight(store,paper_id=p['id'],context=context,evidence_ids=[e['id']],visual_evidence_ids=[e['id']])
    r=request_insight(store,b['id'],origin='agent',model='fixture')
    assert b['visual_evidence_ids']==[e['id']] and r['scope']['max_images']==1


def test_no_benchmark_examples_in_shared_provider_instructions():
    import ast
    root=Path(__file__).resolve().parents[1]/'src/research_knowledge'
    for module in ['analysis.py','insights.py','critique.py','need_workflow.py','synthesis.py',
                   'synthesis_revisions.py','search_workflow.py','experiment_plans.py','autoplanning.py']:
        tree=ast.parse((root/module).read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node,ast.keyword) and node.arg=='instructions':
                text=ast.get_source_segment((root/module).read_text(encoding='utf-8'),node.value)
                assert 'Bike' not in text and 'monthly' not in text


def test_claim_guard_uses_actual_experiment_id_for_an_unseen_subject(store,seeded,context):
    from test_contracts import V3Provider
    from research_knowledge.contracts import validate_separation
    p,e,r=seeded;o,_=V3Provider().analyze(context,[e],[])
    o['claims'][0]['text']='Assay-X9 improved according to the current experiment'
    with pytest.raises(ValueError,match='Experiment-specific'):validate_separation(o,[e],context={'experiment_id':'Assay-X9'})


def test_audit_cautions_come_from_recorded_conditions_not_fixed_benchmark_rules(store):
    record={'id':'AR-other','protocol_id':'unknown-protocol','experiment_id':'other-round','status':'completed',
            'fold_results':[{'metric':'IoU','score':0.5}],'scope_limits':['Patient grouping fixed; fixture observation only'],
            'verification':'synthetic fixture'}
    store.put('audit_result',record);bind_knowledge(store,'other-topic','audit_result',record['id'])
    context=prepare_round_context(store,project_id='other-topic',round_id='next',question='IoU',constraints=[])
    caution=json.dumps(context['project_cautions'])
    assert 'Patient grouping' in caution
    assert all(term not in caution for term in ['days16-19','days20-end','RMSLE','monthly'])
