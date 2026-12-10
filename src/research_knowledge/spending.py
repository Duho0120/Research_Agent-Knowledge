"""Shared durable USD budget. Unknown usage holds reservations and blocks further spend."""
from decimal import Decimal
from .store import uid,now,dump

class Budget:
 def __init__(self,store,key='six-stage-20261101',limit='2.00'):
  self.store=store;self.key=key;self.limit=Decimal(limit)
 def reserve(self,maximum,stage):
  maximum=Decimal(str(maximum))
  if maximum<=0:raise ValueError('Positive reservation required')
  with self.store.connect() as db:
   db.execute('BEGIN IMMEDIATE')
   import json
   rows=[json.loads(x[0]) for x in db.execute("SELECT payload FROM records WHERE kind='spend'")];rows=[r for r in rows if r['budget_id']==self.key]
   if any(r['status']=='unknown' for r in rows):raise ValueError('Unknown bill blocks further calls')
   committed=sum(Decimal(r['actual_usd'] if r['status']=='settled' else r['maximum_usd']) for r in rows)
   if committed+maximum>self.limit:raise ValueError('Shared dollar budget exhausted before call')
   r={'id':uid('SP'),'budget_id':self.key,'stage':stage,'status':'reserved','maximum_usd':str(maximum),'actual_usd':None,'created_at':now()}
   self.store.put_in(db,'spend',r)
  return r
 def settle(self,r,cost,usage=None,seconds=None):
  r.update(status='settled' if cost is not None else 'unknown',actual_usd=str(cost) if cost is not None else None,usage=usage,duration_seconds=seconds)
  self.store.put('spend',r)
 def report(self):
  rows=[r for r in self.store.all('spend') if r['budget_id']==self.key]
  return {'budget_id':self.key,'limit_usd':str(self.limit),'krw_accounting_rate':2000,'rate_is_conservative_budget_assumption_not_live_fx':True,
   'maximum_krw_at_accounting_rate':str(self.limit*2000),'calls':rows,'known_actual_usd':str(sum(Decimal(r['actual_usd']) for r in rows if r['actual_usd'] is not None)),
   'unknown_calls':sum(r['status']!='settled' for r in rows)}

from .validation_budget import BoundedProvider
class BudgetedLLM(BoundedProvider):
 def __init__(self,provider,budget):
  if provider.model!='gpt-5.5' or provider.max_output_tokens!=4000:raise ValueError('Budgeted high-cost calls require gpt-5.5 and exactly 4000 output cap')
  super().__init__(provider,max_input_bytes=60000);self.budget=budget
 def json_call(self,**kw):
  size=self.preflight(**kw)
  reservation=self.budget.reserve(Decimal(size+4096)*Decimal('0.000005')+Decimal('0.12'),kw['name'])
  from time import perf_counter
  start=perf_counter()
  try:return self.provider.json_call(**kw)
  finally:
   from .telemetry import normalize_usage,estimate_cost
   usage=normalize_usage(getattr(self.provider,'last_usage',{}));meta=getattr(self.provider,'last_metadata',{})
   cost=estimate_cost(usage,meta.get('response_model'),service_tier=meta.get('service_tier'))['estimated_usd']
   self.budget.settle(reservation,cost,usage,perf_counter()-start)
