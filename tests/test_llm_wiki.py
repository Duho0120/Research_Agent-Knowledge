from copy import deepcopy
import json,re
import pytest
from research_knowledge import llm_wiki as lw
from research_knowledge.approval import decide
from research_knowledge.round_memory import prepare_round_context,validate_round_context,search_memory
from research_knowledge.wiki import export_wiki
from research_knowledge.store import dump
from research_knowledge.validation_budget import BoundedProvider


def packet(store,seeded,topic='Evaluation conditions',project='research-project'):
    p,e,r=seeded
    return lw.prepare(store,project_id=project,topic=topic,question='What conditions can be retained from the selected source?',sources=[{'kind':'evidence','id':e['id']}])


def content(p):
    s=p['sources'][0]
    return {'title':p['topic'],'claim_changes':[],'claims':[{'id':'C-method','text':'The selected paper compares a baseline under a fixed split.',
      'kind':'paper_statement','source_refs':[{'source_id':s['id'],'quote':s['text']}],'conditions':'Supplied excerpt only; not a universal evaluation rule'}],
      'retired_claims':[],'conflicts':[],'open_questions':['Applicability and actual empirical effects are unknown'],
      'related_pages':[],'unreviewed_scope':'Only the selected source excerpt was read; no whole-paper understanding or new experiment.'}


def apply_content(store,p,o=None):
    return lw.apply(store,lw.propose(store,p['id'],content=o or content(p))['id'])


class Fake:
    model='test-model';last_usage={};last_metadata={}
    def __init__(self,o):self.o=o;self.calls=0
    def json_call(self,**kw):
        self.calls+=1
        return deepcopy(self.o),{'input_tokens':100,'output_tokens':50,'total_tokens':150}


def test_fake_model_generate_apply_retrieve_export_preserves_provenance(store,seeded,tmp_path):
    p=packet(store,seeded);r=lw.request_update(store,p['id'],model='test-model')
    assert r['status']=='pending';fake=Fake(content(p))
    with pytest.raises(PermissionError):lw.generate(store,p['id'],request_id=r['id'],provider=fake)
    assert fake.calls==0
    decide(store,r['id'],approve=True,note='Fixture fake-provider authorization')
    c=lw.generate(store,p['id'],request_id=r['id'],provider=fake)
    assert c['origin']=='model_generated' and not store.all('wiki_head')
    revision=lw.apply(store,c['id']);v=lw.view(store,p['page_id'])
    assert v['sources_current'] and not v['execution_authority']
    hits=search_memory(store,p['project_id'],'baseline')
    assert hits and hits[0]['role']!='paper_claim' and hits[0]['role']!='experimental_observation'
    assert any(h['metadata'].get('origin')=='model_generated' for h in hits)
    export_wiki(store,tmp_path/'vault')
    text=(tmp_path/'vault/topic_wiki'/(p['page_id']+'.md')).read_text(encoding='utf-8')
    assert 'model_generated' in text and 'E-fixture' in text
    assert store.all('usage')[0]['stage']=='wiki_update_proposal' and fake.calls==1
    with pytest.raises(ValueError):lw.generate(store,p['id'],request_id=r['id'],provider=fake)


@pytest.mark.parametrize('mutation',['quote','kind','silent_drop','unknown_link','unknown_source','fake_retired','silent_edit'])
def test_invalid_wiki_changes_are_rejected(store,seeded,mutation):
    p=packet(store,seeded);apply_content(store,p);p=packet(store,seeded);o=content(p)
    if mutation=='quote':o['claims'][0]['source_refs'][0]['quote']='This invented quote is not in any source.'
    elif mutation=='kind':o['claims'][0]['kind']='reported_observation'
    elif mutation=='silent_drop':o['claims'][0]['id']='C-new'
    elif mutation=='unknown_link':o['related_pages']=['WP-fake']
    elif mutation=='unknown_source':o['claims'][0]['source_refs'][0]['source_id']='E:fake'
    elif mutation=='fake_retired':o['retired_claims']=[{'id':'C-nonexistent','reason':'No such previous claim'}]
    else:o['claims'][0]['text']='A changed claim with no explicit revision reason'
    with pytest.raises(ValueError):lw.propose(store,p['id'],content=o)
    assert len(store.all('wiki_revision'))==1


def test_explicit_update_retirement_and_immutable_history(store,seeded):
    p=packet(store,seeded);old=apply_content(store,p);old_copy=deepcopy(old)
    p=packet(store,seeded);o=content(p);o['claims'][0]['text']='Revised interpretation of the same exact excerpt.'
    o['claim_changes']=[{'id':'C-method','reason':'Narrow the wording to the actually supplied excerpt'}]
    new=apply_content(store,p,o)
    assert new['previous_revision_id']==old['id'] and store.get('wiki_revision',old['id'])==old_copy
    p=packet(store,seeded);o=content(p);o['claims'][0]['id']='C-replacement';o['retired_claims']=[{'id':'C-method','reason':'Replace the previous formulation explicitly'}]
    apply_content(store,p,o)
    assert len(store.all('wiki_log'))==3 and len(store.all('wiki_revision'))==3


def test_concurrent_and_double_apply_cannot_overwrite(store,seeded):
    p1=packet(store,seeded);p2=packet(store,seeded)
    c1=lw.propose(store,p1['id'],content=content(p1));c2=lw.propose(store,p2['id'],content=content(p2))
    lw.apply(store,c1['id'])
    with pytest.raises(ValueError):lw.apply(store,c2['id'])
    with pytest.raises(ValueError):lw.apply(store,c1['id'])
    assert len(store.all('wiki_revision'))==1


def test_source_change_stales_rag_context_and_prepared_update(store,seeded):
    p=packet(store,seeded);apply_content(store,p)
    rc=prepare_round_context(store,project_id=p['project_id'],round_id='next',question='baseline',constraints=[])
    update=packet(store,seeded)
    e=store.get('evidence','E-fixture');e['text']='Source was corrected';store.put('evidence',e)
    assert not lw.view(store,p['page_id'])['sources_current']
    assert not validate_round_context(store,rc['id'])['sources_current']
    assert search_memory(store,p['project_id'],'baseline')==[]
    with pytest.raises(ValueError):lw.propose(store,update['id'],content=content(update))
    assert any(i['kind']=='needs_recheck' for i in lw.lint(store,p['project_id'])['issues'])


def test_repair_stale_page_requires_new_sources_and_keeps_old_revision(store,seeded):
    p=packet(store,seeded);old=apply_content(store,p)
    e=store.get('evidence','E-fixture');e['text']='Corrected paper now describes a different fixed evaluation protocol.';store.put('evidence',e)
    with pytest.raises(ValueError,match='identity-checked'):packet(store,seeded)
    from conftest import qualify_fixture_source
    qualify_fixture_source(store,e['paper_id']) # New source text needs a fresh identity review too.
    p=packet(store,seeded);o=content(p);o['claims'][0]['id']='C-corrected';o['retired_claims']=[{'id':'C-method','reason':'Original source was corrected'}]
    new=apply_content(store,p,o)
    assert lw.view(store,p['page_id'])['sources_current'] and new['previous_revision_id']==old['id']
    with pytest.raises(ValueError):lw.check_revision(store,old['id'])


def test_conflicts_persist_and_explicit_resolution_keeps_history(store,seeded):
    p=packet(store,seeded);o=content(p);other=deepcopy(o['claims'][0]);other.update(id='C-hypothesis',kind='interpretation',text='Applicability may depend on the task, not only this excerpt.')
    o['claims'].append(other);o['conflicts']=[{'id':'X-1','claim_ids':['C-method','C-hypothesis'],'status':'unresolved','explanation':'Synthetic illustration: interpretation is not established by the source. Not an actual paper contradiction.','source_refs':deepcopy(other['source_refs'])}]
    apply_content(store,p,o)
    assert any(i['kind']=='unresolved_conflict' for i in lw.lint(store,p['project_id'])['issues'])
    p=packet(store,seeded);o=deepcopy(p['base_content']);o['conflicts']=[]
    with pytest.raises(ValueError):lw.propose(store,p['id'],content=o)
    o=deepcopy(p['base_content']);o['conflicts'][0].update(status='resolved',explanation='Explicit caller resolution for fixture only; evidence support still requires human semantic assessment.')
    apply_content(store,p,o)
    assert not any(i['kind']=='unresolved_conflict' for i in lw.lint(store,p['project_id'])['issues'])


def test_related_pages_project_scope_and_source_type_boundaries(store,seeded):
    p=packet(store,seeded);apply_content(store,p)
    q=lw.prepare(store,project_id=p['project_id'],topic='A second topic',question='How are the topics related?',sources=p['source_refs'],related_pages=[p['page_id']])
    o=content(q);o['related_pages']=[p['page_id']];apply_content(store,q,o)
    assert not search_memory(store,'another-project','baseline')
    with pytest.raises(ValueError):lw.prepare(store,project_id='another-project',topic='t',question='q',sources=p['source_refs'],related_pages=[p['page_id']])
    with pytest.raises(ValueError):lw.prepare(store,project_id=p['project_id'],topic='t',question='q',sources=[{'kind':'provider_output','id':'bad'}])


def test_model_failed_output_quarantined_and_byte_brake_reserves_nothing(store,seeded):
    p=packet(store,seeded);r=lw.request_update(store,p['id'],model='test-model');decide(store,r['id'],approve=True,note='Fake provider fixture')
    fake=Fake(content(p))
    with pytest.raises(ValueError):lw.generate(store,p['id'],request_id=r['id'],provider=BoundedProvider(fake,max_input_bytes=1))
    assert fake.calls==0 and not store.all('usage') and not store.all('task')
    o=content(p);o['claims'][0]['source_refs'][0]['quote']='An invented quote that never occurs.'
    failed=lw.generate(store,p['id'],request_id=r['id'],provider=Fake(o))
    assert failed['status']=='generation_failed' and not store.all('wiki_head')
    with pytest.raises(ValueError):lw.apply(store,failed['id'])
    assert len(store.all('usage'))==1 and store.all('provider_output')


def test_historical_not_run_plan_cannot_be_a_measured_observation(store,seeded):
    from test_plan_memory import draft
    from research_knowledge.plan_memory import record_outcome
    plan,packet0,e=draft(store,seeded)
    outcome=record_outcome(store,plan['id'],status='not_run',note='No experiment',metrics={},conditions={},provenance='fixture')
    p=lw.prepare(store,project_id=plan['project_id'],topic='Control need',question='What was not tested?',sources=[{'kind':'experiment_plan_outcome','id':outcome['id']}])
    o=content(p);o['claims'][0]['kind']='reported_observation'
    with pytest.raises(ValueError):lw.propose(store,p['id'],content=o)
    o['claims'][0]['kind']='interpretation';apply_content(store,p,o)
    with pytest.raises(ValueError):lw.prepare(store,project_id='other',topic='t',question='q',sources=p['source_refs'])


def test_wiki_own_folder_and_user_notes_survive_reexport(store,seeded,tmp_path):
    p=packet(store,seeded);r=apply_content(store,p);vault=tmp_path/'vault';export_wiki(store,vault)
    note=vault/'user_notes'/'my.md';note.write_text('User-owned',encoding='utf-8')
    export_wiki(store,vault)
    for f in vault.rglob('*.md'):
        for link in re.findall(r'\[\[([^\]]+)\]\]',f.read_text(encoding='utf-8')):assert (vault/(link+'.md')).exists(),link
    assert note.read_text(encoding='utf-8')=='User-owned'
    assert store.get('wiki_revision',r['id'])==r


def test_cli_offline_wiki_prepare_propose_apply_show_lint(store,seeded,tmp_path,capsys):
    from research_knowledge.cli import main
    p=packet(store,seeded);file=tmp_path/'change.json';file.write_text(dump(content(p)),encoding='utf-8')
    args=['--data',str(store.root)]
    assert main(args+['wiki-propose',p['id'],'--content',str(file)])==0
    c=json.loads(capsys.readouterr().out);assert c['origin']=='caller_reported'
    assert main(args+['wiki-apply',c['id']])==0
    pending=json.loads(capsys.readouterr().out);assert pending['applied'] is False
    rid=pending['review']['id']
    assert main(args+['policy-review',rid,'--decision','approve','--note','Fixture user reviewed topic candidate'])==0;capsys.readouterr()
    assert main(args+['wiki-apply',c['id'],'--review',rid])==0;capsys.readouterr()
    assert main(args+['wiki-show',p['page_id'],'--format','json'])==0
    assert json.loads(capsys.readouterr().out)['sources_current']
    assert main(args+['wiki-lint','--project',p['project_id']])==0
    assert json.loads(capsys.readouterr().out)['new_provider_calls']==0


def test_source_change_between_validation_and_commit_cannot_create_page(store,seeded,monkeypatch):
    from contextlib import contextmanager
    p=packet(store,seeded);change=lw.propose(store,p['id'],content=content(p))
    original_connect=store.connect;fired=[False]
    class Proxy:
        def __init__(self,db):self.db=db
        def __getattr__(self,key):return getattr(self.db,key)
        def execute(self,sql,*args):
            if sql=='BEGIN IMMEDIATE' and not fired[0]:
                fired[0]=True
                with original_connect() as writer:
                    e=json.loads(writer.execute("SELECT payload FROM records WHERE kind='evidence' AND id='E-fixture'").fetchone()[0])
                    e['text']='Concurrent source correction before writer lock'
                    store.put_in(writer,'evidence',e)
            return self.db.execute(sql,*args)
    @contextmanager
    def guarded():
        with original_connect() as db:yield Proxy(db)
    monkeypatch.setattr(store,'connect',guarded)
    with pytest.raises(ValueError):lw.apply(store,change['id'])
    assert fired[0] and not store.all('wiki_head') and not store.all('wiki_revision') and not store.all('wiki_log')


def test_output_schema_excludes_reported_observation_without_reported_result(store,seeded):
    p=packet(store,seeded)
    enum=[b['properties']['kind']['enum'][0] for b in lw.schema_for(p)['properties']['claims']['items']['anyOf']]
    assert 'reported_observation' not in enum and 'paper_statement' in enum
    from test_plan_memory import draft
    from research_knowledge.plan_memory import record_outcome
    plan,packet0,e=draft(store,seeded)
    r=record_outcome(store,plan['id'],status='not_run',note='No experiment',metrics={},conditions={},provenance='fixture')
    history=lw.prepare(store,project_id=plan['project_id'],topic='not measured',question='q',sources=[{'kind':'experiment_plan_outcome','id':r['id']}])
    assert [b['properties']['kind']['enum'][0] for b in lw.schema_for(history)['properties']['claims']['items']['anyOf']]==['interpretation']
    measured=record_outcome(store,plan['id'],status='user_reported_completed',note='Synthetic caller input, no real training',metrics={'custom_metric':.7},conditions={'split':'fixture'},provenance='synthetic://test')
    result=lw.prepare(store,project_id=plan['project_id'],topic='reported result',question='q',sources=[{'kind':'experiment_plan_outcome','id':measured['id']}])
    assert 'reported_observation' in [b['properties']['kind']['enum'][0] for b in lw.schema_for(result)['properties']['claims']['items']['anyOf']]


def test_literal_escaped_newline_is_rejected_without_rewriting_source(store,seeded):
    e=store.get('evidence','E-fixture');e['text']='First contiguous sentence.\nSecond contiguous sentence.';store.put('evidence',e)
    from conftest import qualify_fixture_source
    qualify_fixture_source(store,e['paper_id'])
    p=packet(store,seeded);o=content(p)
    o['claims'][0]['source_refs'][0]['quote']=e['text'].replace('\n',r'\n')
    from research_knowledge.diagnostics import diagnose
    with pytest.raises(ValueError) as exc:lw.propose(store,p['id'],content=o)
    assert diagnose(exc.value,'task_output_validation')['reason_code']=='exact_source_quote_required'
    assert store.get('evidence','E-fixture')['text']==e['text'] and not store.all('wiki_head')


def mixed_sources_packet(store,seeded):
    from test_plan_memory import draft
    from research_knowledge.plan_memory import record_outcome
    plan,_,e=draft(store,seeded)
    outcome=record_outcome(store,plan['id'],status='user_reported_completed',note='Synthetic user report; no real training',
       metrics={'custom_metric':.7},conditions={'split':'fixture'},provenance='synthetic://schema-test')
    return lw.prepare(store,project_id=plan['project_id'],topic='Mixed evidence',question='Separate source claims, plan context and reported results',
       sources=[{'kind':'evidence','id':e['id']},{'kind':'experiment_plan','id':plan['id']},{'kind':'experiment_plan_outcome','id':outcome['id']}])


@pytest.mark.parametrize('kind,source_index,accepted',[
    ('paper_statement',0,True),('reported_observation',2,True),('interpretation',1,True),
    ('reported_observation',1,False),('reported_observation',0,False),('paper_statement',1,False)])
def test_schema_validates_kind_and_source_pair_in_mixed_inputs(store,seeded,kind,source_index,accepted):
    from jsonschema import Draft202012Validator
    p=mixed_sources_packet(store,seeded);o=content(p)
    s=p['sources'][source_index]
    o['claims'][0].update(kind=kind,source_refs=[{'source_id':s['id'],'quote':s['text']}])
    schema=lw.schema_for(p);Draft202012Validator.check_schema(schema)
    assert Draft202012Validator(schema).is_valid(o)==accepted
    if accepted:lw.validate(o,p)
    else:
        with pytest.raises(ValueError,match='Source type'):lw.validate(o,p)


def test_schema_rejects_unknown_source_and_invented_claim_kind(store,seeded):
    from jsonschema import Draft202012Validator
    p=packet(store,seeded);validator=Draft202012Validator(lw.schema_for(p));o=content(p)
    o['claims'][0]['source_refs'][0]['source_id']='E:invented'
    assert not validator.is_valid(o)
    o=content(p);o['claims'][0]['kind']='verified_fact'
    assert not validator.is_valid(o)


def test_provider_receives_correlated_schema_and_explicit_source_policy(store,seeded):
    from jsonschema import Draft202012Validator
    p=mixed_sources_packet(store,seeded);o=content(p)
    class Capture(Fake):
        def json_call(self,**kw):
            payload=json.loads(kw['content'][0]['text'])
            self.seen_policy=payload['source_policy'];self.seen_schema=kw['schema']
            assert Draft202012Validator(kw['schema']).is_valid(self.o)
            return super().json_call(**kw)
    fake=Capture(o);r=lw.request_update(store,p['id'],model='test-model')
    decide(store,r['id'],approve=True,note='Local capture fixture only')
    result=lw.generate(store,p['id'],request_id=r['id'],provider=fake)
    assert result['status']=='validated_change_not_applied' and fake.calls==1
    policy={r['source_kind']:r['allowed_claim_kinds'] for r in fake.seen_policy}
    assert policy['historical_context']==['interpretation']
    assert 'reported_observation' in policy['reported_result']
    assert not store.all('wiki_head')


def test_generated_claim_id_format_is_enforced_by_output_schema(store,seeded):
 from jsonschema import Draft202012Validator
 p=packet(store,seeded);o=content(p);validator=Draft202012Validator(lw.schema_for(p))
 assert validator.is_valid(o)
 for bad in ('missing_prefix','C-'+('a'*51),'C-한글','C-'):
  o['claims'][0]['id']=bad
  assert not validator.is_valid(o)
