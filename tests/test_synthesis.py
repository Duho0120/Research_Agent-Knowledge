from copy import deepcopy
import json
import pytest
from research_knowledge.synthesis import prepare_corpus,request_synthesis,synthesize,review_synthesis,check_corpus
from research_knowledge.store import digest
from research_knowledge.round_memory import search_memory


class Model:
    model='test-model';last_metadata={};last_usage={}
    def __init__(self,change=None):self.calls=[];self.change=change
    def json_call(self,**kwargs):
        self.calls.append(kwargs);p=json.loads(kwargs['content'][0]['text'])
        refs=[{'paper_id':paper['paper_id'],'evidence_id':paper['evidence'][0]['id'],'quote':paper['evidence'][0]['text'],'paper_statement':'Fixture statement, not a real paper finding'} for paper in p['papers']]
        if kwargs['name']=='multi_paper_synthesis':
            o={'paper_assessments':[{'paper_id':paper['paper_id'],'decision':'use','reason':'Fixture sufficient sections','missing_aspects':[]} for paper in p['papers']],
               'answer_status':'ideas_found','why':'Fixture complementary methods and limits','unreviewed_scope':'Actual model/task transfer and unseen figures unverified',
               'ideas':[{'id':'I-1','title':'Controlled multi-source proposal','proposed_change':'One primary change','expected_benefit':'Unmeasured possibility',
                         'transfer_conditions':'Must test under current baseline','differences':'Different task, not proven transfer','comparison':'Paired comparison with unchanged baseline','reject_if':'No gain or lost source fidelity',
                         'origin':'multi_source','paper_basis':refs,'contributions':[{'paper_id':r['paper_id'],'role':'method' if i==0 else 'condition','explanation':'Fixture contribution'} for i,r in enumerate(refs)]}],
               'cross_paper_findings':[{'relation':'qualify','explanation':'Second source limits the first source transfer','citations':refs}], 'followups':[]}
        else:
            o={'idea_reviews':[{'idea_id':'I-1','verdict':'keep','reason':'Worth discussion, no authority to run','citations':refs}],
               'overall_reason':'Fixture critique only','unreviewed_scope':'No empirical effect measured','followups':[]}
        if self.change:self.change(o,p)
        return o,{'input_tokens':120,'output_tokens':70,'total_tokens':190}


@pytest.fixture
def corpus(store,seeded):
    first,e,unused=seeded;second=dict(first,id='P-second',sha256=digest(b'second fixture'),filename='second.pdf')
    e2=dict(e,id='E-second',paper_id=second['id'],text='The second experimental results constrain baseline accuracy under another evaluation setup.')
    store.save_paper(second,[e2])
    context={'project_id':'generic-project','round_id':'next','experiment_id':'fixture','question':'Compare relevant evidence methods and limitations',
             'objective':'Useful experiment ideas','problem':'Need an evidence-grounded next change','constraints':['No execution or original integration']}
    specs=[{'paper_id':p['id'],'work_key':p['id'],'reading_roles':{k:[ev['id']] for k in ('overview','method','evaluation','limits')}} for p,ev in [(first,e),(second,e2)]]
    c=prepare_corpus(store,context=context,papers=specs)
    r=request_synthesis(store,c['id'],origin='user',model='test-model',intent='Fixture explicitly approves exact corpus generation/review')
    return c,r,specs


def test_multi_source_generation_review_and_rag_preserve_provenance(store,corpus):
    c,r,specs=corpus;p=Model();draft=synthesize(store,c['id'],request_id=r['id'],provider=p)
    done=review_synthesis(store,draft['id'],request_id=r['id'],provider=p)
    assert done['status']=='reviewed_synthesis' and not done['execution_authority'] and not done['planning_eligible']
    assert store.all('analysis')==[] and store.all('audit_result')==[] and len(p.calls)==2
    assert store.get('request',r['id'])['usage']=={'calls':2,'images':0}
    assert r['scope']['paper_sha256'] is None and len(r['scope']['source_manifest']['papers'])==2
    calls=[u for u in store.all('usage') if u.get('kind')=='provider_call']
    assert len(calls)==2 and all(len(u['paper_ids'])==2 and u['shared_multi_paper_cost'] for u in calls)
    cards=search_memory(store,'generic-project','baseline')
    assert any(x['source_id']==done['id'] and len(x['evidence_ids'])==2 for x in cards)


def test_overview_only_can_triage_but_not_support_an_application_idea(store,corpus):
    c,r,specs=corpus;specs[0]['reading_roles']['method']=[]
    shallow=prepare_corpus(store,context=c['context'],papers=specs)
    req=request_synthesis(store,shallow['id'],origin='user',model='test-model',intent='Fixture overview triage')
    invalid=synthesize(store,shallow['id'],request_id=req['id'],provider=Model())
    assert invalid['status']=='synthesis_failed'
    assert store.get('task',invalid['generation_task_id'])['status']=='failed'


def test_shallow_reading_returns_missing_evidence_without_forced_idea(store,corpus):
    c,r,specs=corpus
    for spec in specs:
        for k in ('method','evaluation','limits'):spec['reading_roles'][k]=[]
    shallow=prepare_corpus(store,context=c['context'],papers=specs)
    req=request_synthesis(store,shallow['id'],origin='user',model='test-model',intent='Fixture overview-only inspection')
    def missing(o,p):
        for row in o['paper_assessments']:row.update(decision='read_more',missing_aspects=['method','evaluation','limits'])
        o.update(answer_status='insufficient_evidence',ideas=[],cross_paper_findings=[],followups=[{'kind':'deeper_reading','query':'Read methods and limitations','reason':'Overview cannot establish applicability','blocking_for_plan':True}])
    p=Model(missing);result=synthesize(store,shallow['id'],request_id=req['id'],provider=p)
    assert result['status']=='insufficient_evidence' and len(p.calls)==1
    with pytest.raises(ValueError):review_synthesis(store,result['id'],request_id=req['id'],provider=p)
    assert len(p.calls)==1 and any(x['source_id']==result['id'] for x in search_memory(store,'generic-project','limitations'))


@pytest.mark.parametrize('mutation',['quote','paper_mismatch','missing_contribution','fake_multi','unread_support','one_source_relation','invented_paper','duplicate_assessment'])
def test_invalid_synthesis_is_quarantined_and_not_knowledge(store,corpus,mutation):
    c,r,specs=corpus
    def change(o,p):
        idea=o['ideas'][0]
        if mutation=='quote':idea['paper_basis'][0]['quote']='Not a quote from the provided paper text'
        if mutation=='paper_mismatch':idea['paper_basis'][0]['paper_id']=p['papers'][1]['paper_id']
        if mutation=='missing_contribution':idea['contributions'].pop()
        if mutation=='fake_multi':idea['origin']='single_source'
        if mutation=='unread_support':o['paper_assessments'][0].update(decision='read_more',missing_aspects=['conditions'])
        if mutation=='one_source_relation':o['cross_paper_findings'][0]['citations']=idea['paper_basis'][:1]
        if mutation=='invented_paper':o['paper_assessments'][0]['paper_id']='invented'
        if mutation=='duplicate_assessment':o['paper_assessments'][1]=deepcopy(o['paper_assessments'][0])
    out=synthesize(store,c['id'],request_id=r['id'],provider=Model(change))
    assert out['status']=='synthesis_failed' and not store.all('knowledge_binding') and store.all('provider_output')
    assert store.get('request',r['id'])['usage']['calls']==1


def test_no_transfer_is_not_an_error_and_does_not_require_second_call(store,corpus):
    c,r,specs=corpus
    def none(o,p):
        for row in o['paper_assessments']:row['decision']='not_relevant'
        o.update(answer_status='no_transfer',ideas=[],cross_paper_findings=[])
    p=Model(none);result=synthesize(store,c['id'],request_id=r['id'],provider=p)
    assert result['status']=='no_transfer' and len(p.calls)==1
    assert any(x['source_id']==result['id'] for x in search_memory(store,'generic-project','evidence'))


def test_agent_origin_does_not_self_approve_new_corpus(store,corpus):
    c,r,specs=corpus;pending=request_synthesis(store,c['id'],origin='agent',model='test-model');p=Model()
    with pytest.raises(PermissionError):synthesize(store,c['id'],request_id=pending['id'],provider=p)
    assert not p.calls and pending['status']=='pending'


def test_corpus_question_or_evidence_change_blocks_paid_scope(store,corpus):
    c,r,specs=corpus;c['context']['question']='different question';store.put('paper_corpus',c);p=Model()
    with pytest.raises(ValueError):synthesize(store,c['id'],request_id=r['id'],provider=p)
    assert not p.calls


def test_source_mutation_during_generation_is_detected(store,corpus):
    c,r,specs=corpus
    def mutate(o,p):
        e=store.get('evidence','E-fixture');e['text']+=' changed';store.put('evidence',e)
    result=synthesize(store,c['id'],request_id=r['id'],provider=Model(mutate))
    assert result['status']=='synthesis_failed'


def test_reuse_different_corpus_requires_its_own_approval(store,corpus):
    c,r,specs=corpus;other=prepare_corpus(store,context=dict(c['context'],round_id='other'),papers=specs);p=Model()
    with pytest.raises(ValueError):synthesize(store,other['id'],request_id=r['id'],provider=p)
    assert not p.calls


def test_duplicate_versions_not_counted_as_independent_sources(store,corpus):
    c,r,specs=corpus;specs[1]['work_key']=specs[0]['work_key']
    with pytest.raises(ValueError,match='Duplicate'):prepare_corpus(store,context=c['context'],papers=specs)


def test_review_cannot_keep_multi_source_idea_after_checking_only_one_paper(store,corpus):
    c,r,specs=corpus;draft=synthesize(store,c['id'],request_id=r['id'],provider=Model())
    def incomplete(o,p):o['idea_reviews'][0]['citations'].pop()
    result=review_synthesis(store,draft['id'],request_id=r['id'],provider=Model(incomplete))
    assert result['status']=='synthesis_review_failed' and not store.all('knowledge_binding')


def test_wiki_cli_and_source_revocation(store,corpus,tmp_path,capsys):
    from research_knowledge.wiki import export_wiki
    from research_knowledge.cli import main
    c,r,specs=corpus;draft=synthesize(store,c['id'],request_id=r['id'],provider=Model());done=review_synthesis(store,draft['id'],request_id=r['id'],provider=Model())
    assert main(['--data',str(store.root),'list','paper_synthesis'])==0 and done['id'] in capsys.readouterr().out
    export_wiki(store,tmp_path/'vault')
    assert c['id'] in (tmp_path/'vault'/'syntheses'/(done['id']+'.md')).read_text(encoding='utf-8')
    e=store.get('evidence','E-second');e['superseded']=True;store.put('evidence',e)
    assert search_memory(store,'generic-project','baseline')==[]

def test_single_source_idea_remains_allowed_in_a_multi_paper_investigation(store,corpus):
    c,r,specs=corpus
    def single(o,p):
        idea=o['ideas'][0];idea['paper_basis']=idea['paper_basis'][:1];idea['contributions']=idea['contributions'][:1];idea['origin']='single_source'
    result=synthesize(store,c['id'],request_id=r['id'],provider=Model(single))
    assert result['status']=='draft_synthesis' and result['output']['ideas'][0]['origin']=='single_source'


def test_exact_quote_does_not_make_false_interpretation_verified(store,corpus):
    c,r,specs=corpus
    def overstate(o,p):
        o['ideas'][0]['paper_basis'][0]['paper_statement']='This fixture proves every current model improves without any applicability conditions.'
    draft=synthesize(store,c['id'],request_id=r['id'],provider=Model(overstate))
    # Literal matching deliberately cannot prove semantic entailment. It must
    # remain an unreviewed draft, with no knowledge/execution authority.
    assert draft['status']=='draft_synthesis' and not draft['planning_eligible'] and not store.all('knowledge_binding')
    def reject(o,p):
        o['idea_reviews'][0].update(verdict='reject',reason='Exact quote exists but does not entail the universal interpretation')
    result=review_synthesis(store,draft['id'],request_id=r['id'],provider=Model(reject))
    assert result['review_output']['idea_reviews'][0]['verdict']=='reject'
    assert any(card['role']=='caution' and card['source_id']==result['id'] for card in search_memory(store,'generic-project','baseline'))