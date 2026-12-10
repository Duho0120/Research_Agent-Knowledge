from __future__ import annotations
import shutil
from pathlib import Path
from urllib.parse import quote
from .store import dump


def export_wiki(store, vault):
    vault = Path(vault).resolve()
    # Regenerate only owned machine files; user_notes is never touched.
    vault.mkdir(parents=True,exist_ok=True)
    (vault/"user_notes").mkdir(exist_ok=True)
    for folder in ("papers","evidence","analyses","hypotheses","experiments","requests","concepts","attachments","plans","discoveries","candidates","tasks","plan_drafts","audits","rounds","generated_plans","insights","reading_scopes","followups","corpora","syntheses","literature","literature_needs","experiment_questions","needs","targeted_readings","learning","discussion_plans","discussion_reviews","discussion_outcomes","topic_wiki","topic_wiki_revisions","policy_reviews","paper_contexts","deep_readings","explorations","synthesis_revisions","application_readiness","axis_scopes","axis_transitions","context_reviews","paper_requests"):
        (vault/folder).mkdir(exist_ok=True)

    def write(folder,record_id,body):
        (vault/folder/(record_id+".md")).write_text(body,encoding="utf-8")

    def asset_link(path, page=None):
        src = store.root/path
        if not src.is_file():
            return "기록 없음"
        dest = vault/"attachments"/path
        dest.parent.mkdir(parents=True,exist_ok=True)
        if not dest.exists() or dest.stat().st_size != src.stat().st_size:
            shutil.copyfile(src,dest)
        target = "../attachments/"+quote(path, safe="/")
        if page:
            target += f"#page={page}"
        return target

    for r in store.all('paper_request_summary'):
        write('paper_requests',r['id'],'# 논문 요청 상태와 근거\n\n실험 결과가 아닌 조사·검토 기록입니다.\n\n```json\n'+dump(r)+'\n```\n')
    from .context_review import markdown as context_markdown
    for r in store.all('context_review'):write('context_reviews',r['id'],context_markdown(store,r['id']))
    (vault/'idea_candidates').mkdir(exist_ok=True)
    (vault/'idea_attempts').mkdir(exist_ok=True)
    for candidate in store.all('idea_candidate'):
        lines=['# '+candidate['title'],'','근거 출처 '+candidate['motivation'],'',candidate['proposed_change'],'',
               '작동 가설 '+candidate['mechanism'],'','적용 조건 '+candidate['conditions'],'',
               '이전 후보 '+' · '.join('[[idea_candidates/'+key+']]' for key in candidate['parents']),'']
        lines += ['- '+ref['kind']+' / '+ref['id']+' · '+ref['role']+' · '+ref['reason'] for ref in candidate['sources']]
        from .knowledge_documents import document,markdown as document_markdown
        write('idea_candidates',candidate['id'],document_markdown(document(store,'idea_candidate',candidate['id'])))
    from .experiment_explanation import describe,markdown as explanation_markdown
    (vault/'experiment_notes').mkdir(exist_ok=True)
    for observation in store.all('experiment_memory'):
        description=describe(store,'experiment_memory',observation['id'])
        from .knowledge_documents import document,markdown as document_markdown
        write('experiment_notes',observation['id'],document_markdown(document(store,'experiment_memory',observation['id'])))
    for attempt in store.all('idea_attempt'):
        from .knowledge_documents import document,markdown as document_markdown
        write('idea_attempts',attempt['id'],document_markdown(document(store,'idea_attempt',attempt['id'])))
    papers = store.all("paper")
    (vault/'source_checks').mkdir(exist_ok=True);(vault/'trial_values').mkdir(exist_ok=True)
    from .source_policy import eligibility
    for assessment in store.all('paper_source_assessment'):
        write('source_checks',assessment['id'],'# 논문 자료 신원 검토\n\n'+dump(assessment)+'\n\n현재 관문:\n\n'+dump(eligibility(store,assessment['paper_id']))+'\n')
    for assessment in store.all('trial_value_assessment'):
        write('trial_values',assessment['id'],'# 현재 실험의 시험 가치 평가\n\n모델 판단이며 실행 승인·측정된 개선이 아닙니다.\n\n'+dump(assessment)+'\n')
    for p in papers:
        source=asset_link(p["original"])
        lines=[f"# {p['filename']}","",f"- ID: {p['id']}",f"- 상태: {p['status']}",f"- 원본 SHA256: {p['sha256']}",
               f"- [원본 PDF]({source})",f"- 페이지: {p['page_count']}",
               f"- 추출 본문 문자: {p['total_text_chars']}",f"- 인덱싱 본문 문자: {p['indexed_text_chars']}",
               "- 추출 전체를 보존했습니다. 읽기 순서·OCR·수치 정확성은 별도 확인이 필요합니다.","","## 페이지 처리 상태",""]
        lines += ['## 논문 자료 채택 관문','',dump(eligibility(store,p['id'])),'','자료 보존·독해와 논문 기반 실험 채택은 별도입니다. 미확인·비논문 자료는 새 실험 근거로 채택하지 않습니다.','']
        lines += [f"- p.{x['page']}: text={x['text_status']}, OCR={x['ocr_status']}" for x in p["pages"]]
        lines += ["","## 추출 경고",""]+p["warnings"]+["","## 관련 분석",""]
        lines += [f"- [[analyses/{a['id']}]]" for a in store.all("analysis") if a["paper_id"]==p["id"]]
        items=[e for e in store.all("evidence") if e["paper_id"]==p["id"]]
        primary=[e for e in items if not e.get("superseded") and (e["kind"]=="passage" and e.get("role")=="body") or (not e.get("superseded") and e["kind"] in {"table","figure"})]
        lines += ["","## 문맥이 있는 근거",""]+[f"- [[evidence/{e['id']}]] ({e['kind']}, p.{e['page']}, {e.get('section','')})" for e in primary]
        lines += ["","<details><summary>원문 블록 및 보조 근거 (추적용)</summary>",""]+[f"- [[evidence/{e['id']}]] ({e['kind']}, p.{e['page']})" for e in items if e not in primary]+["","</details>"]
        write("papers",p["id"],"\n".join(lines)+"\n")
    for e in store.all("evidence"):
        p=store.get("paper",e["paper_id"])
        source=asset_link(p["original"],e["page"])
        text=[f"# {e['id']}","",f"- 논문: [[papers/{e['paper_id']}]]",f"- 종류: {e['kind']}",f"- PDF 페이지: {e['page']}",
              f"- 영역: {e['bbox']}",f"- 추출 방식: {e['method']}",f"- 근거 역할: {e.get('role','미분류')}",f"- 섹션: {e.get('section','미분류')}",f"- 이전 묶음 보관본: {e.get('superseded',False)}",f"- 확인 상태: {e['quality']}",f"- [원문 페이지]({source})","","## 추출 내용","",e["text"]]
        if e.get("source_spans"):
            text += ["","## 원문 블록 연결",""]+[f"- [[evidence/{x['evidence_id']}]] — p.{x['page']}, 영역 {x['bbox']}, 문자 {x['start']}:{x['end']}" for x in e["source_spans"]]
        if e.get("asset_bbox"):
            text += ["", f"표 검출 영역과 문맥 이미지 영역은 다릅니다. 문맥 이미지 영역: {e['asset_bbox']}", e.get("structure_note", "")]
        if e.get("asset"):
            text += ["","## 원문 영역","",f"![원문 영역]({asset_link(e['asset'])})"]
        write("evidence",e["id"],"\n".join(text)+"\n")
    for a in store.all("analysis"):
        lines=[f"# 분석 {a['id']}","",f"- 논문: [[papers/{a['paper_id']}]]",f"- 상태: {a['status']}",
               f"- 실험: {a['experiment_id']}",f"- 근거 선택 정책: {a.get('retrieval_version','legacy — 이전 검색 기록')}","","## 연구 질문","",a["context"]["question"],"","## 논문 주장과 근거",""]
        if a.get("contract_version",2)<3:
            lines += ["이전 형식 분석: 논문 주장과 적용 해석이 문장 안에 혼재할 수 있어 별도 검토가 필요합니다.",""]
        if a.get("origin") == "local_revalidation_of_recorded_output":
            audit=a.get("local_revalidation_audit",{})
            lines += ["## 로컬 출처 재검토 이력", "",
                      f"- 원래 실패 분석: [[analyses/{a['source_analysis_id']}]]",
                      f"- 기존 호출 사용량 ID: {a['source_usage_id']} (새 호출 아님)",
                      f"- 정확한 원문 일치로 출처 정정: {len(audit.get('source_corrections',[]))}건",
                      f"- 미확인 인용으로 제외한 주장: {len(audit.get('rejected_claims',[]))}건",
                      "- 인용 문구를 고쳐 맞추지 않았습니다. 사람의 원문 승인이나 의미 검증 완료가 아닙니다.", ""]
            for correction in audit.get('source_corrections',[]):
                lines += [f"- 원래 주장 {correction['original_index']}: [[evidence/{correction['from_evidence_id']}]] → [[evidence/{correction['to_evidence_id']}]] (인용 원문 동일)"]
            for rejected in audit.get('rejected_claims',[]):
                lines += [f"- 원래 주장 {rejected['original_index']} 제외: {rejected['reason']}. 거절된 원문 출력은 진단 저장소에만 보존합니다."]
            lines += [""]
        coverage=a.get("coverage")
        if coverage:
            lines += ["## 모델 입력 범위", "", f"- 본문 모드: {coverage['mode']}",
                      f"- 원문 블록 전달: {coverage['native_blocks_fully_supplied']} / {coverage['native_source_blocks']}",
                      f"- 전체 native text 전달: {coverage['complete_native_text_supplied']}",
                      f"- 이미지 전달 페이지: {coverage['visual_pages_supplied']}",
                      "- 입력 범위이며 정독·증명 검증·OCR 정확도를 보장하지 않습니다.", ""]
        review=a.get("paper_review")
        if review:
            labels={"research_question":"논문의 질문","method_summary":"방법","main_findings":"주요 결과","applicability_limits":"적용 한계","unreviewed_components":"미검증 구성요소"}
            for key,label in labels.items():
                value=review.get(key)
                lines += [f"## {label}","", "\n".join(value) if isinstance(value,list) else str(value), ""]
        if a.get("review_findings"):
            message=("모델 비판 검토는 완료됐습니다. 다음 지적은 추가 원문 검토를 위한 경고이며 사람의 원문 승인이나 원래 에이전트 실행 허가가 아닙니다."
                     if a.get('critical_review_status')=='completed_model_review_not_human_approval'
                     else "이 경고가 기록된 검토 응답은 계약 검증을 통과하지 않았습니다. 추가 원문 검토를 위한 경고이며 사람 승인이나 실행 허가가 아닙니다.")
            lines += ["## 비판 검토 경고 (의미·사람 검토와 구분)", "", message, ""]
            if a.get('latest_critical_review_id'):lines += [f"- 최근 모델 검토: [[tasks/{a['latest_critical_review_id']}]]", ""]
            for finding in a['review_findings']:
                lines += [f"- {finding['claim_id']}: {finding['verdict']} — {finding['reason']}"]
            lines += [""]
        for c in a["claims"]:
            lines += [f"- {c['text']} ([[evidence/{c['evidence_id']}]])",f"> {c['quote']}",f"주장 ID: {c.get('id','legacy')}, 출처 검토: {c.get('review_status','미검토')}. 인용 존재 검사만 통과했습니다.",f"검토 신호: {', '.join(c.get('risk_flags',[])) or '특정 위험 신호 없음; 의미 검증 완료가 아님'}"]
        lines += ["", "## 현재 실험에 대한 해석 (논문 자체 주장과 별도)", ""]
        for item in a.get("application_interpretations",[]):
            lines += [f"- {item['text']}",f"맥락: {item['context_basis']}",f"불확실성: {item['uncertainty']}"]
        lines += ["", "## 추가 확인 필요", ""]+[f"- {x}" for x in a.get("additional_reading_required",[])]
        lines += ["","## 한계 및 미분석 상태",""]+[f"- {x}" for x in a["limitations"]]
        lines += ["","## 선택된 근거",""]+[f"- [[evidence/{x}]]" for x in a["selected_evidence_ids"]]
        lines += ["","## 적용 가설",""]+[f"- [[hypotheses/{x}]]" for x in a["hypotheses"]]
        lines += ["","## Vision 해석 (미검증)",""]+[dump(x) for x in a["visual_observations"]]
        write("analyses",a["id"],"\n".join(lines)+"\n")
    for h in store.all("hypothesis"):
        lines=[f"# {h['title']}","",f"- ID: {h['id']}",f"- 작성 근거: {h['origin']}",f"- 상태: {h['status']}",f"- 계획 반영 가능: {h.get('planning_eligible',False)}",f"- 근거 검토: {h.get('evidence_review_status','미검토')}",
               f"- 논문: [[papers/{h['paper_id']}]]","","## 변경 제안","",h["change"],"","## 적용 조건과 차이","",h["conditions"],
               "","## 검증 방법","",h["test"],"","## 기각 기준","",h["reject_if"],"","## 근거",""]
        lines += [f"- [[evidence/{e}]]" for e in h["evidence_ids"]]
        lines += ["","## 실험 결과",""]+[f"- [[experiments/{x}]]" for x in h.get("result_ids",[])]
        lines += ["","결과는 기록된 조건에서의 관찰이며 일반적 사실로 승격하지 않습니다."]
        write("hypotheses",h["id"],"\n".join(lines)+"\n")
        # A concept starts as an explicit hypothesis topic, never an uncited general fact.
        concept=[f"# 적용 방법: {h['title']}","",f"[[hypotheses/{h['id']}]]", "", "## 변경 방법", "", h['change'], "", "## 적용 조건", "", h['conditions'], "", "## 비교 방법", "", h['test'], "", "## 기각 기준", "", h['reject_if'], "", "## 원문 근거", ""]
        concept += [f"- [[evidence/{eid}]]" for eid in h['evidence_ids']]
        concept += ["", "## 해석 범위", "", "가설에서 파생된 적용 메모. 독립적으로 검증된 일반 원리나 실험 개선 결과가 아님.", ""]
        write("concepts",h['id'],"\n".join(concept))
    for x in store.all("result"):
        write("experiments",x["id"],f"# 실험 결과 {x['experiment_id']}\n\n[[hypotheses/{x['hypothesis_id']}]]\n\n결과: {x['outcome']}\n\n검증 수준: {x['verification']}\n\n```json\n{dump(x['metrics'])}\n```\n\n{x['note']}\n")
    for r in store.all("request"):
        write("requests",r["id"],f"# 논문 조사 요청 {r['id']}\n\n상태: {r['status']}\n\n## 이유\n\n{r['reason']}\n\n## 연구 질문\n\n{r['question']}\n\n## 승인 범위\n\n```json\n{dump(r['scope'])}\n```\n\n사용자 결정: {r['decision_by'] or '승인 대기'}\n\nAPI/UI 피드백 연결은 후속 구현입니다. CLI의 approve/deny가 사용자 결정 경계입니다.\n")
    from .insights import check_bundle
    for bundle in store.all('insight_bundle'):
        try:check_bundle(store,bundle['id']);fresh=True
        except ValueError:fresh=False
        text=[f"# 질문별 읽기 범위 {bundle['id']}","",f"- 논문: [[papers/{bundle['paper_id']}]]",f"- 출처 최신 상태: {fresh}",
              "- 전체 논문 검토 아님. 실험 질문에 필요한 범위를 선택했습니다.","",dump(bundle['context']),"",dump(bundle['reading_scope']),"", "## 근거", ""]
        text += [f"- [[evidence/{eid}]]" for eid in bundle['evidence_ids']]
        write('reading_scopes',bundle['id'],'\n'.join(text)+'\n')
    for item in store.all('research_insight'):
        text=[f"# 실험 인사이트 {item['id']}","",f"- 상태: {item['status']}",f"- 프로젝트: {item['project_id']} / 회차: {item['round_id']}",
              f"- 읽기 범위: [[reading_scopes/{item['bundle_id']}]]",f"- 생성: [[tasks/{item['generation_task_id']}]]",
              "- 아이디어와 모델 검토는 사람의 원문 승인·실험 실행 허가·측정 결과가 아닙니다.","", "## 질문", "", item['context']['question'],"", "## 아이디어와 적용 조건", "",dump(item.get('output')),"", "## 아이디어 검토", "",dump(item.get('review_output')),"", "## 후속 요청", ""]
        text += [f"- [[followups/{fid}]]" for fid in item.get('followup_ids',[])]
        from .knowledge_documents import document,markdown as document_markdown
        write('insights',item['id'],document_markdown(document(store,'research_insight',item['id']))+'\n읽기 범위: [[reading_scopes/'+item['bundle_id']+']]\n생성: [[tasks/'+item['generation_task_id']+']]\n')
    from .literature import note_view
    for n in store.all('literature_note'):
        try:v=note_view(store,n)
        except ValueError:continue
        text=[f"# 등록 논문·읽기 메모: {v['title']}","",f"- 읽기 상태: {v['reading_level']}",
              "- 현재 실험의 필요가 생겼을 때 찾는 기록이며 읽기 순서/우선순위 큐가 아닙니다.",
              "- 활용 가능성은 가설이고 부분 이해는 미검증 메모입니다. 실험 근거나 실행 승인으로 사용하지 않습니다.","", "## 주제·활용 후보", "",dump({'topics':v['known_topics'],'possible_uses':v['possible_uses']}),"", "## 읽고 파악한 내용", "",v['reading_note'] or '본문 읽기 기록 없음 또는 출처 변경으로 재확인 필요',"", "## 남은 질문", "",dump(v['open_questions']),"", "## 실제 읽기 근거", "",dump(v['evidence_refs'])]
        if n.get('previous_note_id'):text += ["",f"- 이전 메모: [[literature/{n['previous_note_id']}]]"]
        write('literature',n['id'],'\n'.join(text)+'\n')
    for n in store.all('literature_need'):
        text=[f"# 이번 회차의 문헌 필요: {n['question']}","",f"- 상태: {n['status']}",n['reason'],"", "- 자동 읽기·검색·유료 호출 없음. 현재 질문에 맞는 참고 위치입니다.", ""]
        text += [f"- [[literature/{h['note_id']}]] · {h['reading_level']}" for h in n['hits']]
        text += ["", "## 선택한 추가 읽기 제안", ""]+[dump(r) for r in store.all('reading_intent') if r['need_id']==n['id']]
        write('literature_needs',n['id'],'\n'.join(text)+'\n')
    from .synthesis import check_corpus
    for c in store.all('paper_corpus'):
        try:check_corpus(store,c['id']);fresh=True
        except ValueError:fresh=False
        text=[f"# 여러 논문 읽기 묶음 {c['id']}","",c['context']['question'],"",f"- 출처 최신 상태: {fresh}",
              "- 역할 표시는 근거 선택 범위이며 실제 이해·의미 검증 완료가 아닙니다.","- 이번 경로는 텍스트 근거만 전송합니다.",""]
        for p in c['packets']:
            text += [f"## {p['title']}","",f"- [[papers/{p['paper_id']}]] / [[reading_scopes/{p['bundle_id']}]]",
                     f"- 깊이: {p['scope_state']} / 누락 역할: {p['missing_roles']}","",dump(p['reading_roles']),""]
        write('corpora',c['id'],'\n'.join(text)+'\n')
    for r in store.all('paper_synthesis'):
        text=[f"# 논문 간 아이디어 종합 {r['id']}","",f"- 상태: {r['status']}",f"- [[corpora/{r['corpus_id']}]]",
              f"- 원 제안 모델 생성: [[tasks/{r['generation_task_id']}]]","- 모델 해석이며 실험 결과·사람 승인·실행 허가가 아닙니다.","", "## 논문별 판단과 종합 아이디어","",dump(r.get('output')),"", "## 비판 검토","",dump(r.get('review_output')),"", "## 후속 요청",""]
        text += [f"- [[followups/{fid}]]" for fid in r.get('followup_ids',[])]
        if r.get('revision_id'):
            from .synthesis_revisions import check_revision
            packet,base,original_corpus=check_revision(store,r['revision_id'])
            text += ['', '## 연구자 수정안과 새 독립 검토', '',
                     '위 아이디어는 원 제안을 연구자가 수정한 결과입니다. 원 모델이 이 수정본을 생성했다고 해석하지 않습니다.', '',
                     f"- 원 비판 검토: [[syntheses/{base['id']}]]", f"- 수정 근거: {packet['note']}",
                     f"- 수정본: [[synthesis_revisions/{packet['id']}]]", f"- 새 검토: [[tasks/{r['review_task_id']}]]"]
            write('synthesis_revisions',packet['id'],'# 연구자 수정안 (독립 검토 별도)\n\n'+dump(packet)+'\n')
        from .knowledge_documents import document,markdown as document_markdown
        write('syntheses',r['id'],document_markdown(document(store,'paper_synthesis',r['id']))+'\n'+ '\n'.join(text))
    from .questioning import questions_markdown
    from .need_workflow import learning_view
    for q in store.all('experiment_questions'):
        write('experiment_questions',q['id'],questions_markdown(q))
    for n in store.all('need_packet'):
        assessments=[a for a in store.all('need_assessment') if a['packet_id']==n['id']]
        text=[f"# 질문별 지식 검토 {n['id']}","",n['question']['question'],"",
              "검토는 입력자 또는 모델의 판단이며 의미적 정확성의 증명이 아닙니다.","",dump({'status':n['status'],'required_aspects':n['required_aspects'],'assessments':assessments}),"",
              "## 이번 질문의 논문 참고 위치",""]
        text += [f"- [[literature/{v['note_id']}]]" for v in n['literature_leads']]
        write('needs',n['id'],'\n'.join(text)+'\n')
    for r in store.all('targeted_reading'):
        text=[f"# 필요한 부분의 읽기 제안 {r['id']}","",r['reason'],"",dump(r),"",
              "## 원문 범위와 읽기 기록",""]
        for link in store.all('reading_scope_link'):
            if link['reading_id']==r['id']:
                text += [f"- [[reading_scopes/{link['bundle_id']}]]"]
                text += [dump(x) for x in store.all('reading_receipt') if x['scope_id']==link['id']]
        write('targeted_readings',r['id'],'\n'.join(text)+'\n')
    for r in store.all('experiment_learning'):
        v=learning_view(store,r)
        text=[f"# 실험 판단과 회차 기록 {r['id']}","",r['question'],"",
              f"- 이전 회차: {r['round_id']}",f"- 출처 최신 상태: {v['source_current']}",
              "- 기존 개선축 변경·실험 실행 권한 없음. 다음 회차의 조건에서 다시 판단해야 합니다.","",
              "## 아이디어와 기존 개선축 판단","",dump(v['decision']),"","## 전달받은 결과 (직접 검증 아님)","",dump(v['outcomes'])]
        write('learning',r['id'],'\n'.join(text)+'\n')
    labels={'state_confirmation':'상태·사용자 정보 확인','execution_permission':'실험 실행 허가 요청','paper_search':'외부 논문 탐색 허가','source_review':'원문 인용 확인','deeper_reading':'관련 부분 추가 읽기'}
    for item in store.all('followup'):
        need=item['need'];text=[f"# {labels[need['kind']]}","",f"- 상태: {item['status']}",f"- 원인 기록: {item['source_kind']} / {item['source_id']}",
              "- 검색·실행은 수행하지 않았습니다. 이 기록은 승인도 아닙니다.","",need['query'],"",need['reason']]
        if item.get('request_id'):text += ["",f"- 별도 논문 검색 승인: [[requests/{item['request_id']}]]"]
        write('followups',item['id'],'\n'.join(text)+'\n')
    from .telemetry import usage_report, report_markdown
    (vault/"usage.md").write_text(report_markdown(usage_report(store)),encoding="utf-8")
    for plan in store.all("plan"):
        assessment=plan["assessment"]
        text=[f"# 실험 계획 {plan['id']}", "", f"- 가설: [[hypotheses/{plan['hypothesis_id']}]]",
              f"- 상태: {plan['status']}", f"- 적합성 판단: {assessment['decision']}",
              f"- 축 제안: {plan['axis_transition']['action']}", f"- 기존 상태 해시: {plan['state_sha256']}",
              "- 원래 에이전트 상태는 변경하지 않습니다. 제안 승인과 실제 실행은 별개입니다.", ""]
        if plan.get('round_context_id'):
            text += [f"- 다음 회차: {plan.get('target_round_id')}",
                     f"- 이전 지식 검색 근거: [[rounds/{plan['round_context_id']}]]",
                     "- 검색 결과는 참고이며 출처 승인/계획 승인과 별개입니다.", ""]
        for key,value in assessment.items():
            text += [f"## {key}", "", value if isinstance(value,str) else dump(value), ""]
        write("plans",plan["id"],"\n".join(text)+"\n")
    for candidate in store.all("candidate"):
        write("candidates",candidate["id"],f"# {candidate['title']}\n\n- DOI: {candidate['doi']}\n- 상태: 메타데이터 후보, 본문 미열람\n- 판본 유형: {candidate.get('version_type')}\n- [출판 원문 위치]({candidate['landing_url']})\n\n서지 검색 결과를 읽은 논문의 주장으로 취급하지 않습니다.\n")
    for discovery in store.all("discovery"):
        text=[f"# 외부 논문 검색 {discovery['id']}","",f"- 상태: {discovery['status']}",f"- 질문: {discovery['query']}",
              "- Crossref 서지 메타데이터 검색이며 본문 분석과 구분합니다.",""]
        text += [f"- [[candidates/{cid}]]" for cid in discovery['candidates']]
        write("discoveries",discovery['id'],"\n".join(text)+"\n")
    for task in store.all("task"):
        text=[f"# 모델 검토 {task['stage']}","",f"- 상태: {task['status']}",f"- 모델: {task['model']}",
              "- 모델의 선별/비판 검토 결과이며 인간 승인이나 실증 검증이 아닙니다.",""]
        output=task.get('output') or {}
        for row in output.get('decisions',[]):
            text += [f"- [[candidates/{row['candidate_id']}]]: {row['decision']} — {row['reason']}",row.get('version_warning','')]
        for row in output.get('claim_audit',[]):
            text += [f"- {row['claim_id']}: {row['verdict']} — {row['reason']}",f"> {row['quote']}"]
        if isinstance(output.get('assessment'),dict):
            text += ["",f"계획 판단: {output['assessment'].get('decision','기록 없음')}",output['assessment'].get('rationale','기록 없음')]
        elif isinstance(output.get('assessment'),str):
            text += ["","맥락 판단: "+output['assessment']]
        text += ["", "## 차단 사유", ""]+output.get('blocking_issues',[])
        write("tasks",task['id'],"\n".join(text)+"\n")
    for draft in store.all('plan_draft'):
        a=draft['assessment']
        write('plan_drafts',draft['id'],f"# 계획 초안\n\n[[tasks/{draft['task_id']}]]\n\n판단: {a['decision']}\n\n{a['rationale']}\n\n모델 검토 초안이며 원래 에이전트 실행 승인이 아닙니다.\n")
    for result in store.all('audit_result'):
        # Historical Bike tables must never rename an arbitrary task's metric.
        protocol=next((p for p in store.all('audit_protocol') if p['id']==result.get('protocol_id')),None)
        from .experiment import CANDIDATES
        bike_layout=bool(protocol and protocol.get('spec',{}).get('candidates')==CANDIDATES)
        if not bike_layout:
            write('audits',result['id'],"# 격리 검증 기록\n\n실험별 원본 필드입니다. 지표·분할을 다른 과제의 형식으로 추정하지 않습니다.\n\n```json\n"+dump(result)+"\n```\n")
            continue
        text=[f"# Bike 전용 시간 가중치 검증 {result['id']}","",f"- 상태: {result['status']}",f"- 원본 데이터 사본 SHA256: {result['source_sha256']}",
              f"- 출처 분석: [[analyses/{result['analysis_id']}]]", f"- 프로토콜: {result['protocol_id']}", "- 원래 에이전트 연결 및 제출 없음", "", "| 검증 구간 | linear RMSLE | tail RMSLE | tail - linear |", "|---|---:|---:|---:|"]
        for row in result['fold_results']:
            scores=row['scores'];text += [f"| {row['name']} | {scores['linear_ramp_0.6_1.4']['rmsle']:.6f} | {scores['tail30_boost2']['rmsle']:.6f} | {row['tail_minus_linear']:+.6f} |"]
        text += ["", "각 검증 구간의 관찰입니다. 서로 겹치는 과거 데이터와 한 seed의 비교이며 실제 월말 예측, 유의성 또는 논문 기법의 성능 개선을 입증하지 않습니다."]
        write('audits',result['id'],"\n".join(text)+"\n")
    for gp in store.all('grounded_plan'):
        text=[f"# LLM 기반 다음 계획 {gp['id']}","",f"- 상태: {gp['status']}",
              f"- 프로젝트/회차: {gp['project_id']} / {gp['round_id']}",
              f"- 검색 근거: [[rounds/{gp['context_id']}]]",
              f"- 생성 작업: [[tasks/{gp['generation_task_id']}]]",
              "- 계획 생성/검토는 실행 허가나 사람의 원문 승인과 별개입니다.", ""]
        if gp.get('review_task_id'):text += [f"- 비판 검토: [[tasks/{gp['review_task_id']}]]", ""]
        if gp.get('audit_result_id'):text += [f"- 격리 결과: [[audits/{gp['audit_result_id']}]]", ""]
        if gp.get('output'):text += ["## 계획과 근거", "", dump(gp['output']), ""]
        text += ["## 추가 조사 요청 (사용자 승인 대기)", ""]+[f"- [[requests/{rid}]]" for rid in gp.get('research_request_ids',[])]
        text += ['','## 유형별 후속 요청','']+[f"- [[followups/{fid}]]" for fid in gp.get('followup_ids',[])]
        write('generated_plans',gp['id'],'\n'.join(text)+'\n')
    from .llm_wiki import markdown as topic_markdown,lint as wiki_lint
    for h in store.all('wiki_head'):
        body=topic_markdown(store,h['id'])+'\n## 변경 이력\n\n'+'\n'.join(f"- [[topic_wiki_revisions/{r['id']}]]" for r in store.all('wiki_revision') if r['page_id']==h['id'])+'\n'
        write('topic_wiki',h['id'],body)
    for r in store.all('wiki_revision'):
        write('topic_wiki_revisions',r['id'],f"# 주제 지식 버전 · {r['id']}\n\n- 현재 문서: [[topic_wiki/{r['page_id']}]]\n- 작성 출처: {r['origin']}\n- 이전 버전: {r['previous_revision_id']}\n\n이전 내용과 조건을 보존한 기록입니다. 최신 지식 여부는 현재 문서에서 확인하세요.\n\n"+dump(r)+'\n')
    if store.all('wiki_head'):
        write('topic_wiki','index','# 주제 위키 색인\n\n'+'\n'.join(f"- [[topic_wiki/{h['id']}]] — {h['topic']} / {h['project_id']}" for h in store.all('wiki_head'))+'\n\n- [[topic_wiki/log]]\n')
        write('topic_wiki','log','# 위키 적용 이력\n\n'+'\n'.join(f"- {r['created_at']} · {r['event']} · [[topic_wiki_revisions/{r['revision_id']}]]" for r in sorted(store.all('wiki_log'),key=lambda r:r['created_at']))+'\n')
    from .reading_context import markdown as reading_markdown
    for kind,folder in (('paper_context','paper_contexts'),('deep_reading','deep_readings')):
        for r in store.all(kind):write(folder,r['id'],reading_markdown(store,kind,r['id']))
    from .research_policy import review_markdown as policy_review_markdown
    for r in store.all('policy_review'):write('policy_reviews',r['id'],policy_review_markdown(store,r['id']))
    from .axis_scope import markdown as axis_markdown
    for kind,folder in (('axis_scope','axis_scopes'),('axis_transition','axis_transitions')):
        for r in store.all(kind):write(folder,r['id'],axis_markdown(store,kind,r['id']))
    from .application_readiness import checked as checked_readiness
    for row in store.all('application_readiness'):
        try:
            r=checked_readiness(store,row['id'])
            body='# 논문 성공 조건과 로컬 적용 전제\n\n'+dump(r)+'\n'
        except ValueError:body='# 적용 전제 재확인 필요\n\n원문 또는 로컬 산출물이 바뀌었습니다. 이전 판정을 현재 상태로 사용하지 않습니다.\n'
        write('application_readiness',row['id'],body)
    from .exploration import markdown as exploration_markdown
    for r in store.all('literature_exploration'):write('explorations',r['id'],exploration_markdown(store,r['id']))
    from .plan_memory import plan_markdown,review_markdown,outcome_markdown
    for kind,folder,render in (('experiment_plan','discussion_plans',plan_markdown),('experiment_plan_review','discussion_reviews',review_markdown),('experiment_plan_outcome','discussion_outcomes',outcome_markdown)):
        for r in store.all(kind):write(folder,r['id'],render(store,r['id']))
    from .round_memory import round_context_markdown,validate_round_context
    for context in store.all('round_context'):
        freshness=validate_round_context(store,context['id'])
        text=round_context_markdown(context)+f"\n출처 최신 상태 확인: {freshness['sources_current']}. 변경되면 새 참고 자료를 준비해야 합니다.\n"
        write('rounds',context['id'],text)
    index=["# 연구 지식 저장소","","자동 생성 문서는 각 폴더에 있습니다. 사용자 메모는 user_notes에 작성하세요.","","## 논문",""]
    index += [f"- [[papers/{p['id']}]] — {p['filename']}" for p in papers]
    index += ["","## 가설",""]+[f"- [[hypotheses/{h['id']}]] — {h['title']} ({h['status']})" for h in store.all("hypothesis")]
    index += ["","모델 가설은 출처와 적용 계획을 사람이 명시적으로 검토하기 전에는 계획에 반영할 수 없습니다.","","## 조사 요청",""]+[f"- [[requests/{r['id']}]] — {r['status']}" for r in store.all("request")]
    index += ["", "## 계획과 사용량", "", "- [[usage]] — 호출·토큰·추정 비용"]
    index += [f"- [[plans/{p['id']}]] — {p['status']}" for p in store.all("plan")]
    index += ["", "## 탐색·모델 검토·격리 관찰", ""]
    for kind,folder in (("discovery","discoveries"),("task","tasks"),("plan_draft","plan_drafts"),("audit_result","audits")):
        index += [f"- [[{folder}/{record['id']}]] — {record['status']}" for record in store.all(kind)]
    index += ["", "## 다음 회차 참고 자료 (검색 입력 / 실행 승인 아님)", ""]
    index += [f"- [[rounds/{r['id']}]] — {r['project_id']} / {r['round_id']}" for r in store.all('round_context')]
    index += ["", "## LLM 기반 다음 계획 (실행 승인 별도)", ""]
    index += [f"- [[generated_plans/{gp['id']}]] — {gp['status']}" for gp in store.all('grounded_plan')]
    index += ["", "## 실험 질문별 논문 인사이트 (실행 승인 별도)", ""]
    index += [f"- [[insights/{r['id']}]] — {r['status']}" for r in store.all('research_insight')]
    index += ["", "## 유형별 후속 요청", ""]+[f"- [[followups/{r['id']}]] — {labels[r['need']['kind']]} / {r['status']}" for r in store.all('followup')]
    index += ["", "## 여러 논문 읽기·아이디어 종합", ""]
    index += [f"- [[corpora/{r['id']}]]" for r in store.all('paper_corpus')]
    index += [f"- [[syntheses/{r['id']}]] — {r['status']}" for r in store.all('paper_synthesis')]
    index += ["", "## 필요할 때 찾는 등록 논문·읽기 메모 (읽기 순서 아님)", ""]
    index += [f"- [[literature/{n['id']}]] — {n['reading_level']}" for n in store.all('literature_note')]
    index += [f"- [[literature_needs/{n['id']}]] — {n['question']}" for n in store.all('literature_need')]
    index += ["", "## 질문·선택 읽기·회차 학습 기록", ""]
    for kind,folder in (("experiment_questions","experiment_questions"),("need_packet","needs"),("targeted_reading","targeted_readings"),("experiment_learning","learning")):
        index += [f"- [[{folder}/{r['id']}]]" for r in store.all(kind)]
    index += ['', '## 논문 적용 판단·관찰 기반 계획·독립 검토 (실행 권한 없음)', '']
    for kind,folder in (('experiment_plan','discussion_plans'),('experiment_plan_review','discussion_reviews'),('experiment_plan_outcome','discussion_outcomes')):
        index += [f"- [[{folder}/{r['id']}]] — {r['status']}" for r in store.all(kind)]
    index += ['', '## 현재 개선축·고정 요소·별도 전환 제안 (기존 에이전트 상태 아님)', '']
    for kind,folder in (('axis_scope','axis_scopes'),('axis_transition','axis_transitions')):
        index += [f"- [[{folder}/{r['id']}]]" for r in store.all(kind)]
    index += ['', '## 논문 조건과 로컬 적용 전제 (실행 허가 아님)', '']
    index += [f"- [[application_readiness/{r['id']}]] — {r['route']}" for r in store.all('application_readiness')]
    index += ['', '## 논문 아이디어별 첫 실험·후속 최대 3회·축적한 관찰', '']
    index += [f"- [[explorations/{r['id']}]] — {r['status']} / {len(r['attempts'])}/4" for r in store.all('literature_exploration')]
    index += ['', '## 주제별 지식 통합 (부분 지식·출처 검토 필요)', '']
    index += [f"- [[topic_wiki/{h['id']}]] — {h['topic']}" for h in store.all('wiki_head')]
    for project in sorted({h['project_id'] for h in store.all('wiki_head')}):
        index += ['', f'### {project} · 위키 점검', '', dump(wiki_lint(store,project))]
    index += ['', '## 전체 맥락 지도·질문별 심화 독해', '']
    for kind,folder in (('paper_context','paper_contexts'),('deep_reading','deep_readings')):
        index += [f"- [[{folder}/{r['id']}]] — {r['status']}" for r in store.all(kind)]
    index += ['', '## 사용자 검토가 필요한 지식·실험안 변경', '']
    index += [f"- [[policy_reviews/{r['id']}]] — {r['status']}" for r in store.all('policy_review')]
    index += ['', '## 과거 관찰과 현재 실험의 조건 대조', '']
    index += [f"- [[context_reviews/{r['id']}]] — {r['comparison']['route']}" for r in store.all('context_review')]
    index += ['', '## 논문 요청의 진행·보류·실패 기록', '']
    index += [f"- [[paper_requests/{r['id']}]] — {r['status']}" for r in store.all('paper_request_summary')]
    (vault/"README.md").write_text("\n".join(index)+"\n",encoding="utf-8")
    return {"vault":str(vault),"papers":len(papers),"evidence":len(store.all("evidence")),"hypotheses":len(store.all("hypothesis"))}
