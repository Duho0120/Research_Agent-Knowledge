import pytest
from research_knowledge.literature import register_literature,search_literature,lookup_for_need,propose_need_reading,registry_views
from research_knowledge.round_memory import prepare_round_context,validate_round_context
from research_knowledge.insights import prepare_insight


def candidate(store,key='C-one',title='Citation evaluation with NLI'):
    return store.put('candidate',{'id':key,'title':title,'doi':'10.fixture/'+key,'landing_url':'https://example.invalid/'+key,'authors':['Fixture author'],'version_type':'preprint'})


def metadata(store,c,project='project'):
    return register_literature(store,project_id=project,source_kind='candidate',source_id=c['id'],reading_level='metadata_only',
        known_topics=['citation','NLI'],possible_uses=['May help inspect citation support; not yet read'],open_questions=['Need actual methods and conditions'])


def test_register_many_candidates_without_reading_queue_or_calls(store):
    for n in range(6):metadata(store,candidate(store,'C-'+str(n),'Citation candidate '+str(n)))
    assert len(registry_views(store,'project'))==6
    assert not store.all('task') and not store.all('request') and not store.all('reading_intent')
    assert all(not n['automatic_reading'] and not n['execution_authority'] for n in store.all('literature_note'))


def test_current_need_selects_relevant_pointer_without_reading_all_registered(store):
    c=candidate(store);note=metadata(store,c)
    register_literature(store,project_id='project',source_kind='candidate',source_id=candidate(store,'C-temperature','Battery temperature control')['id'],
        reading_level='metadata_only',known_topics=['temperature'],possible_uses=['May relate to heat control'],open_questions=['Need conditions'])
    need=lookup_for_need(store,project_id='project',round_id='round-3',question='Does a citation actually support the claim?',reason='Current output has unsupported citations',query='citation NLI')
    assert [h['note_id'] for h in need['hits']]==[note['id']]
    plan=propose_need_reading(store,need['id'],note['id'],required_aspects=['support evaluation method','metric limitations'],reason='Needed for this current error')
    assert plan['action']=='obtain_full_text_with_permission' and plan['status']=='proposed_not_executed'
    assert not store.all('task') and not store.all('request') and len(store.all('reading_intent'))==1
    assert not search_literature(store,'different-project','citation')


def test_unread_metadata_cannot_become_a_factual_reading_summary(store):
    c=candidate(store)
    with pytest.raises(ValueError,match='Unseen metadata'):
        register_literature(store,project_id='p',source_kind='candidate',source_id=c['id'],reading_level='metadata_only',
            known_topics=['NLI'],possible_uses=[],open_questions=[],reading_note='This paper proves a method works')


def test_overview_note_has_exact_source_but_no_experiment_authority(store,seeded):
    p,e,req=seeded
    n=register_literature(store,project_id='project',source_kind='paper',source_id=p['id'],reading_level='overview_read',
        known_topics=['baseline'],possible_uses=['Possible fixed-comparison reference'],open_questions=['Methods and applicability still unknown'],
        reading_note='Only this supplied passage has been inspected.',evidence_refs=[{'evidence_id':e['id'],'quote':e['text']}])
    hits=search_literature(store,'project','baseline')
    assert hits[0]['note_id']==n['id'] and hits[0]['reading_level']=='overview_read'
    assert hits[0]['use']=='literature_pointer_only_not_experiment_evidence' and not hits[0]['execution_authority']
    context=prepare_round_context(store,project_id='project',round_id='round-4',question='baseline',constraints=['Reference only'])
    assert context['literature_leads'] and not context['hits'] and not context['supporting_evidence']
    assert not store.all('memory_card') and not store.all('task')


def test_false_quote_rejected_and_metadata_does_not_fill_missing_source(store,seeded):
    p,e,req=seeded
    with pytest.raises(ValueError):
        register_literature(store,project_id='project',source_kind='paper',source_id=p['id'],reading_level='overview_read',known_topics=['baseline'],
            possible_uses=[],open_questions=[],reading_note='Read',evidence_refs=[{'evidence_id':e['id'],'quote':'A fabricated quotation that was never in this paper'}])


def test_reading_history_is_preserved_and_source_change_hides_old_understanding(store,seeded):
    p,e,req=seeded
    first=register_literature(store,project_id='project',source_kind='paper',source_id=p['id'],reading_level='metadata_only',known_topics=['baseline'],possible_uses=[],open_questions=['Unread'])
    second=register_literature(store,project_id='project',source_kind='paper',source_id=p['id'],reading_level='overview_read',known_topics=['baseline'],possible_uses=[],open_questions=['Need methods'],reading_note='A partial source reading',evidence_refs=[{'evidence_id':e['id'],'quote':e['text']}])
    assert second['previous_note_id']==first['id'] and len(store.all('literature_note'))==2 and len(registry_views(store,'project'))==1
    e['text']='A changed source passage';store.put('evidence',e)
    lead=search_literature(store,'project','baseline')[0]
    assert lead['reading_level']=='needs_recheck' and lead['reading_note'] is None and lead['evidence_refs']==[]


def test_registry_changes_make_old_need_and_context_stale(store):
    note=metadata(store,candidate(store))
    context=prepare_round_context(store,project_id='project',round_id='round-1',question='citation',constraints=['Reference only'])
    need=lookup_for_need(store,project_id='project',round_id='round-1',question='citation',reason='Need source support',query='citation')
    metadata(store,candidate(store,'C-two','More citation methods'))
    assert not validate_round_context(store,context['id'])['sources_current']
    with pytest.raises(ValueError,match='changed'):propose_need_reading(store,need['id'],note['id'],required_aspects=['methods'],reason='Need methods')


def test_no_match_is_an_explicit_local_result_not_a_web_search(store):
    metadata(store,candidate(store))
    need=lookup_for_need(store,project_id='project',round_id='round-1',question='unrelated need',reason='new experiment problem',query='photosynthesis')
    assert need['status']=='no_matching_registered_literature' and not need['hits']
    assert need['provider_calls']==0 and not need['external_search_performed'] and not store.all('request')


def test_focused_note_is_bound_to_its_actual_reading_scope(store,seeded):
    p,e,req=seeded;ctx={'project_id':'project','round_id':'round-1','experiment_id':'fixture','question':'baseline','objective':'source test','problem':'need methods','constraints':['No execution']}
    b=prepare_insight(store,paper_id=p['id'],context=ctx,evidence_ids=[e['id']])
    n=register_literature(store,project_id='project',source_kind='paper',source_id=p['id'],reading_level='focused_read',known_topics=['baseline'],possible_uses=['Potential comparison insight'],open_questions=['Empirical effect unmeasured'],reading_note='Read this explicitly scoped source, not all paper pages',evidence_refs=[{'evidence_id':e['id'],'quote':e['text']}],bundle_id=b['id'])
    assert registry_views(store,'project')[0]['reading_level']=='focused_read'
    assert propose_need_reading(store,lookup_for_need(store,project_id='project',round_id='later',question='baseline',reason='new problem',query='baseline')['id'],n['id'],required_aspects=['new conditions'],reason='Check current task applicability')['action']=='inspect_stored_source'


def test_registry_cli_and_wiki_expose_reading_level_not_priority(store,tmp_path,capsys):
    from research_knowledge.cli import main
    from research_knowledge.wiki import export_wiki
    n=metadata(store,candidate(store))
    assert main(['--data',str(store.root),'literature-find','--project','project','--round','next','--question','check citation','--reason','current need','--query','NLI'])==0
    assert n['id'] in capsys.readouterr().out
    export_wiki(store,tmp_path/'vault')
    page=(tmp_path/'vault'/'literature'/(n['id']+'.md')).read_text(encoding='utf-8')
    assert 'metadata_only' in page and '읽기 순서/우선순위 큐가 아닙니다' in page