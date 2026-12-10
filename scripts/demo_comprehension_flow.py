"""Inspectable staged demo: synthetic model outputs only, never a real paid study."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tests'))
from test_reading_context import read_both,plan_and_review
from research_knowledge import reading_context as rc,llm_wiki as lw,research_policy as policy
from research_knowledge.store import Store,dump
from research_knowledge.round_memory import prepare_round_context
from research_knowledge.plan_memory import record_outcome,plan_markdown,review_markdown
from research_knowledge.wiki import export_wiki
OUT=ROOT/'output/comprehension-flow-20261101/demo-verified'

def main():
 OUT.mkdir(exist_ok=True,parents=True)
 if (OUT/'synthetic-demo-result.json').exists():raise ValueError('Demo already exists; use a new isolated output, never silently overwrite evidence')
 rows=[]
 for label,decision,domain in [('sufficient','applicable','citation-evaluation-fixture'),('insufficient','needs_more_evidence','image-evaluation-fixture'),
  ('conflicting','conflicting','chemical-measurement-fixture'),('no-transfer','no_transfer','forecasting-fixture')]:
  target=OUT/'synthetic'/label;s,c,cp,b,m,p,cr,dp,dr=read_both(target,domain=domain,decision=decision,visual=label=='sufficient')
  packet,plan,review=plan_and_review(s,b,p,cr,dr);gate=rc.application_gate(s,b['id'],context_id=cr['id'],deep_id=dr['id'])
  notice=policy.review_request(s,'experiment_plan',plan['id'])
  row={'case':label,'domain':domain,'gate':gate,'plan_decision':plan['output']['experiment_plan']['decision'],
   'independent_review':review['output']['verdict'],'pending_user_review':notice['id'],'synthetic_model_calls':len(m.calls),'real_api_calls':0,'actual_experiment':False}
  (target/'reading-context.ko.md').write_text(rc.markdown(s,'paper_context',cr['id']),encoding='utf-8')
  (target/'deep-reading.ko.md').write_text(rc.markdown(s,'deep_reading',dr['id']),encoding='utf-8')
  (target/'plan.ko.md').write_text(plan_markdown(s,plan['id']),encoding='utf-8')
  (target/'critical-review.ko.md').write_text(review_markdown(s,review['id']),encoding='utf-8')
  if label=='sufficient':
   wp=lw.prepare(s,project_id=c['project_id'],topic='source-method-support',question=c['question'],sources=[{'kind':'evidence','id':'E-method'},{'kind':'paper_context','id':cr['id']},{'kind':'deep_reading','id':dr['id']},{'kind':'experiment_plan','id':plan['id']}])
   req=lw.request_update(s,wp['id'],model=p.model,origin='user',intent='Synthetic demo; no real API')
   change=lw.generate(s,wp['id'],request_id=req['id'],provider=p);pending=policy.apply_wiki(s,change['id'])
   # No simulated user decision here: keep the demonstrable review candidate pending.
   (OUT/'step4-wiki-proposal.json').write_text(dump({'synthetic_only':True,'change':change,'policy_result':pending}),encoding='utf-8')
   (OUT/'step4-wiki-review.ko.md').write_text(policy.review_markdown(s,pending['review']['id']),encoding='utf-8')
   record_outcome(s,plan['id'],status='not_run',note='Synthetic demonstration; experiment not executed',metrics={},conditions={},provenance='synthetic://not-run')
   context=prepare_round_context(s,project_id=c['project_id'],round_id='r2',question='source method assumptions comparison',constraints=['No execution'])
   (OUT/'step4-next-round.json').write_text(dump({'synthetic_only':True,'context':context}),encoding='utf-8')
   row.update(wiki_change_status=pending['status'],next_round_hits=len(context['hits']),next_round_cautions=len(context['project_cautions']),retrieval_api_calls=context['new_provider_calls'])
   export_wiki(s,OUT/'synthetic-vault')
   (OUT/'step1-context-demo.ko.md').write_text(rc.markdown(s,'paper_context',cr['id']),encoding='utf-8')
   (OUT/'step2-deep-demo.ko.md').write_text(rc.markdown(s,'deep_reading',dr['id']),encoding='utf-8')
   (OUT/'step3-plan-demo.ko.md').write_text(plan_markdown(s,plan['id']),encoding='utf-8')
   (OUT/'step3-critical-review-demo.ko.md').write_text(review_markdown(s,review['id']),encoding='utf-8')
   (OUT/'step3-user-review-demo.ko.md').write_text(policy.review_markdown(s,notice['id']),encoding='utf-8')
  row['synthetic_model_calls']=len(m.calls);rows.append(row)
  print(dump({'case':label,'gate':gate['status'],'plan':row['plan_decision'],'real_api_calls':0}),flush=True)
 result={'synthetic_only':True,'source':'Deterministic structural fixtures; NOT real paid-model quality evidence','cases':rows,'real_api_calls':0,'actual_experiments':0}
 (OUT/'synthetic-demo-result.json').write_text(dump(result),encoding='utf-8')
 lines=['# 5단계 격리 흐름 시연','', '이 문서는 합성 논문·가상 실험 맥락·테스트 모델 응답으로 구조를 검증한 결과입니다. 실제 논문 분석이나 연구 성능 개선을 입증하지 않습니다.','',
  '| 사례 | 독해 관문 | 계획 판단 | 비판 검토 |','|---|---|---|---|']
 for r in rows:lines += [f"| {r['case']} | {r['gate']['status']} | {r['plan_decision']} | {r['independent_review']} |"]
 lines += ['','- keep은 계획 결론 유지이며, hold 사례에서는 보류를 유지한다는 뜻입니다.',
  '- 실험 계획과 새 위키 변경안은 사용자 검토 대기로 남겨 두었습니다. 적용·실험 실행을 승인하지 않았습니다.',
  '- 다음 회차는 맥락 지도·심화 독해·계획·미실행 기록을 RAG로 조회합니다. 후보 위키는 아직 활성 지식이 아닙니다.',
  '- 명시적인 합성 사용자 승인 뒤 활성 위키를 RAG로 재사용하는 경로는 별도 자동 테스트에서 확인합니다.',
  '- 실제 OCR은 로컬 엔진 테스트로 별도 확인하며, 이 시연의 Vision은 이미지 첨부·출처 해시·필수 이미지 누락 차단의 구조 검증입니다. 실제 Vision API 판단 검증은 아닙니다.']
 (OUT/'step5-synthetic-results.ko.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
if __name__=='__main__':main()
