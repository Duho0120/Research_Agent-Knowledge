"""Offline standalone acceptance demo on a copy of real paid plan/review records."""
from pathlib import Path
import argparse,json,sqlite3,shutil,re
from research_knowledge.store import Store,dump,digest
from research_knowledge.plan_memory import archive_plan,record_outcome,plan_view
from research_knowledge.round_memory import prepare_round_context,round_context_markdown,validate_round_context,search_memory
from research_knowledge.telemetry import usage_report
from research_knowledge.questioning import prepare_questions
from research_knowledge.need_workflow import prepare_need
from research_knowledge.wiki import export_wiki


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',default='output/bike-experiment-plan-20261031/store')
    parser.add_argument('--output',default='output/standalone-knowledge-20261031/final')
    args=parser.parse_args();source=Path(args.source).resolve();out=Path(args.output).resolve()
    if (out/'acceptance.json').exists() or (out/'store/knowledge.sqlite3').exists():raise ValueError('Choose a fresh demo output; existing records are never overwritten')
    source_db=source/'knowledge.sqlite3';before=digest(source_db.read_bytes())
    store=Store(out/'store')
    with sqlite3.connect(source_db.as_uri()+'?mode=ro',uri=True) as src,sqlite3.connect(store.db_path) as dst:src.backup(dst)
    paths={p['original'] for p in store.all('paper')} | {e['asset'] for e in store.all('evidence') if e.get('asset')}
    for relative in paths:
        src=(source/relative).resolve();dst=(store.root/relative).resolve()
        if not src.is_relative_to(source) or not dst.is_relative_to(store.root):raise ValueError('Asset path outside isolated store')
        if src.is_file():dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst)
    initial_usage=usage_report(store)
    plan=store.all('experiment_plan')[0];project=plan['project_id'];v=plan_view(store,plan['id'])
    assert v['sources_current'] and v['reuse_status']=='keep'
    indexing=archive_plan(store,plan['id'])
    outcome=record_outcome(store,plan['id'],status='not_run',note='Standalone plan/review demo only; comparison adapter and final protocol are not ready. No new training or submission occurred.',metrics={},conditions={},provenance='User-authorized isolated development session; no execution requested')
    query='무가중치 대조군 논문 적용 조건'
    rc=prepare_round_context(store,project_id=project,round_id='next-round-offline-demonstration',question=query,
       constraints=['Historical snapshot only; current original state unknown','Discussion only; no training, submission or original integration','No new paid call'])
    assert any(c['source_id']==plan['id'] for c in rc['hits'])
    assert any(c['source_kind']=='experiment_plan_review' for c in rc['project_cautions'])
    assert any(c['source_id']==outcome['id'] for c in rc['project_cautions'])
    assert {e['page'] for e in rc['supporting_evidence']}=={4,5,16}
    assert not rc['project_observations'] and not search_memory(store,'another-project',query)
    snapshot={'project_id':project,'experiment_id':'historical-bike-next-question','round_id':'next-round-offline-demonstration',
      'objective':'평가 조건을 무리하게 바꾸지 않고 기존 시간 가중치 비교의 해석 공백을 검토',
      'success_criterion':'논문 적용 조건과 관찰 기반 비교 후보의 출처를 구분해 검토할 수 있는가',
      'current_axis':'미확인: 과거 사본이며 원래 에이전트 현재 상태를 조회하지 않음','current_axis_status':'unknown','provenance':'Historical isolated records only; this next-round question is a demonstration, not original runtime state',
      'constraints':rc['current_constraints'],
      'observations':[{'id':'OBS-saved-control-gap','statement':'저장된 이전 비교에는 무가중치 대조군이 없었음. 현재 결과나 개선 효과를 뜻하지 않음','source_ref':plan['id'],'status':'reported'}],
      'gaps':[{'id':'G-applicability','kind':'knowledge','unknown':'검토한 CV 논문의 적용 조건과 무가중치 대조군 후보의 출처',
        'decision':'기존 관찰 기반 후보를 논문 방법으로 잘못 채택하지 않을지 검토','why_now':'다음 회차 후보를 검토하기 전 출처와 한계를 확인',
        'observation_ids':['OBS-saved-control-gap'],'alternatives':['기존 방향 유지','조건부 비교 후보 검토','변경 보류'],'required_context':[]}]}
    questions=prepare_questions(store,snapshot)
    need=prepare_need(store,questions_id=questions['id'],question_id='Q-G-applicability',snapshot=snapshot,query=query,
      required_aspects=['논문 적용 조건'],aspect_scopes={'논문 적용 조건':'paper_content'})
    assert any(s['kind']=='paper_evidence' for s in need['sources'])
    assert any(c['source_kind']=='experiment_plan' for c in need['historical_context'])
    assert not any(c['kind']=='plan_decision' for c in need['sources'])
    vault=out/'vault';export_wiki(store,vault)
    note=vault/'user_notes'/'preservation-check.md';note.write_text('사용자 메모 보존 검사',encoding='utf-8');export_wiki(store,vault)
    assert note.read_text(encoding='utf-8')=='사용자 메모 보존 검사'
    broken=[]
    for path in vault.rglob('*.md'):
        for target in re.findall(r'\[\[([^\]]+)\]\]',path.read_text(encoding='utf-8')):
            if not (vault/(target+'.md')).is_file():broken.append({'file':str(path),'target':target})
    assert not broken
    # Change and restore only a copied source; never the paid source store.
    evidence=store.get('evidence',rc['supporting_evidence'][0]['id'])
    corrected=dict(evidence,text='DEMONSTRATION ONLY: source was replaced; old plan is now stale')
    store.put('evidence',corrected)
    stale=validate_round_context(store,rc['id']);assert not stale['sources_current']
    assert not search_memory(store,project,query)
    store.put('evidence',evidence)
    restored=validate_round_context(store,rc['id']);assert restored['sources_current']
    assert usage_report(store)==initial_usage
    assert digest(source_db.read_bytes())==before
    (out/'next-round.json').write_text(dump(rc),encoding='utf-8');(out/'next-round.ko.md').write_text(round_context_markdown(rc),encoding='utf-8')
    (out/'question-snapshot.json').write_text(dump(snapshot),encoding='utf-8');(out/'need-packet.json').write_text(dump(need),encoding='utf-8')
    report={'source_database_unchanged':True,'project_id':project,'plan_id':plan['id'],'review_ids':[r['id'] for r in v['reviews']],
       'not_run_outcome_id':outcome['id'],'indexing':indexing,'round_context_id':rc['id'],'retrieved_kinds':sorted({c['source_kind'] for c in rc['hits']}),
       'retrieved_paper_pages':sorted({e['page'] for e in rc['supporting_evidence']}),'recorded_observations_not_promoted_to_measurements':not rc['project_observations'],
       'need_packet_id':need['id'],'need_status':need['status'],'raw_source_count':len(need['sources']),
       'source_change_check':stale,'source_restored_check':restored,'other_project_returns_no_hits':True,'user_note_preserved':True,'broken_wiki_links':broken,
       'new_provider_calls':0,'new_tokens':0,'new_api_cost_usd':'0','prior_paid_usage_preserved':initial_usage['provider_calls'],
       'round_context_utf8_bytes':len(dump(rc).encode('utf-8')),'need_packet_utf8_bytes':len(dump(need).encode('utf-8')),'payload_size_note':'Stored context sizes only, not provider input tokens; no inference performed. Optimization not attempted.',
       'training_runs':0,'submissions':0,'original_integration':False,'execution_authority':False}
    (out/'acceptance.json').write_text(dump(report),encoding='utf-8')
    (out/'README.ko.md').write_text(f'''# 분리된 논문 기능 완성본 검토 자료

[Obsidian 지식 저장소](vault/README.md) · [다음 회차 참고 묶음](next-round.ko.md) · [동작 확인 결과](acceptance.json)

이번 자료는 실제 gpt-5.5 계획·독립 검토 결과의 사본에서 만들었습니다. 원본 저장소를 변경하지 않았습니다. 추가 API 호출·토큰·비용은 0이며 학습·제출·기존 에이전트 연결은 수행하지 않았습니다. 사본의 usage에는 과거 유료 2회가 그대로 남아 있으므로 이번 새 비용으로 합산하지 않습니다.

## 직접 볼 순서

1. [계획](vault/discussion_plans/{plan['id']}.md): 논문 직접 적용은 보류, 관찰 기반 후보는 조건부 유지입니다. 논문 주장·관찰·기대 효과·미완료 조건을 구분합니다.
2. [독립 검토](vault/discussion_reviews/{v['reviews'][0]['id']}.md): keep은 토론 후보 유지입니다.
3. [미실행 기록](vault/discussion_outcomes/{outcome['id']}.md): 측정값이 없으며 실제 개선으로 기록하지 않습니다.
4. [다음 회차 검색](next-round.ko.md): 한국어 질문으로 이전 계획·비판 검토·미실행 사유와 원문 4·5·16쪽을 함께 회수합니다. 검색은 FTS5이며 범용 의미 검색이 아닙니다.
5. [필요 기반 입력](need-packet.json): 원문은 근거 입력, 이전 계획/검토는 historical_context로 전달됩니다. 충분성은 아직 평가하지 않았으며 자동 재독·새 LLM 호출은 없습니다.

## 확인된 경계

- 다른 프로젝트 검색 결과 없음.
- 사본의 원문을 바꾸면 이전 참고 묶음이 즉시 stale이 되고 계획이 활성 검색에서 제외됩니다. 원문 복원 후 다시 검사했습니다.
- 사용자 메모를 보존하며 위키의 내부 링크가 모두 연결됩니다.
- 기각·보류·실패·미측정 처리와 여러 분야의 지표 보존은 별도 로컬 테스트로 검사합니다. Bike 이외의 실제 모델 품질 검증은 별도입니다.

이 자료는 사용 가능한 독립 CLI·저장·검색·내보내기 결과물입니다. 자동 원문 획득, 인증된 승인 UI와 기존 연구 루프 연결, 범용 실험 실행 어댑터, OCR/비전의 모든 논문 정확성 보장은 포함하지 않습니다. 기존 고정 Bike 실행기와 구분합니다.
''',encoding='utf-8')
    print(dump(report))


if __name__=='__main__':main()
