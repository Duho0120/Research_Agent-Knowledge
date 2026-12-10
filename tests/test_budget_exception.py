import pytest
from research_knowledge.store import Store
from research_knowledge.paper_budget import PaperBudget,settings

def setup(tmp_path):
 l=Store(tmp_path/'ledger');b=PaperBudget('approved-operation',ledger=l)
 r=b.reserve('0.34','previous');b.settle(r,'0.34')
 l.put('paper_budget_exception',{'id':'EX-test','operation_id':b.key,'day_kst':b.day(),'status':'approved','max_calls':1,
  'stage':'paper_context_mapping','per_request_krw':1300,'max_additional_krw':520,'user_instruction':'Explicit fixture approval'})
 return b

def test_exception_one_call_shared_with_original_ledger(tmp_path):
 b=setup(tmp_path);assert settings(b.ledger)['per_request_krw']==700
 b.check('0.25');r=b.reserve('0.25','paper_context_mapping');assert r['budget_exception_id']=='EX-test'
 b.settle(r,'0.24')
 with pytest.raises(ValueError):b.reserve('0.01','paper_context_mapping')
 assert len(b.report()['calls'])==2

@pytest.mark.parametrize('case',['other_operation','other_stage','above_call_limit','expired','other_daily_spend'])
def test_exception_cannot_expand_other_scopes(tmp_path,case):
 b=setup(tmp_path)
 if case=='other_operation':b=PaperBudget('different-operation',ledger=b.ledger);amount='0.36';stage='paper_context_mapping'
 else:amount='0.25';stage='paper_context_mapping'
 if case=='other_stage':stage='wiki_update_proposal'
 if case=='above_call_limit':amount='0.27'
 if case=='expired':
  e=b.ledger.get('paper_budget_exception','EX-test');e['day_kst']='2000-01-01';b.ledger.put('paper_budget_exception',e)
 if case=='other_daily_spend':
  from research_knowledge.paper_budget import configure
  configure(b.ledger,daily_krw=900)
 with pytest.raises(ValueError):b.reserve(amount,stage)
