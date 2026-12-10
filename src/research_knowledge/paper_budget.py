"""Configurable per-question and KST daily limits shared across knowledge stores."""
from pathlib import Path
from decimal import Decimal
from datetime import datetime,timezone,timedelta
import json
from .store import Store,uid,now
DEFAULTS={'per_request_krw':700,'daily_krw':5000,'krw_per_usd':2000,'warning_fraction':'0.8','timezone':'Asia/Seoul'}
ROOT=Path(__file__).resolve().parents[2]
def positive(value):
 d=Decimal(str(value))
 if not d.is_finite() or d<=0:raise ValueError('Positive finite policy amounts required')
 return d

def settings(ledger):
 try:r=ledger.get('paper_policy','current')
 except ValueError:r={'id':'current',**DEFAULTS}
 for k in ('per_request_krw','daily_krw','krw_per_usd'):positive(r[k])
 if not 0<Decimal(r['warning_fraction'])<1:raise ValueError('Warning fraction must be between zero and one')
 return r

def configure(ledger,**values):
 if set(values)-set(DEFAULTS):raise ValueError('Unknown policy field')
 r={**settings(ledger),**values,'id':'current'}
 for k in ('per_request_krw','daily_krw','krw_per_usd'):positive(r[k])
 if r['timezone']!='Asia/Seoul' or not 0<Decimal(r['warning_fraction'])<1:raise ValueError('Explicit KST policy and valid warning fraction required')
 r['updated_at']=now()
 return ledger.put('paper_policy',r)

class PaperBudget:
 def __init__(self,operation_id,*,ledger=None,clock=None):
  if not isinstance(operation_id,str) or not operation_id.strip():raise ValueError('Explicit operation ID groups one experiment question across stages')
  self.key=operation_id;self.ledger=ledger if ledger is not None else Store(ROOT/'data/policy-ledger');self.clock=clock or (lambda:datetime.now(timezone.utc))
 def day(self):return self.clock().astimezone(timezone(timedelta(hours=9))).date().isoformat()
 def reserve(self,maximum,stage,_check_only=False):
  maximum=positive(maximum);day=self.day()
  with self.ledger.connect() as db:
   db.execute('BEGIN IMMEDIATE')
   p=settings(self.ledger);rate=positive(p['krw_per_usd']);amount=maximum*rate
   rows=[json.loads(r[0]) for r in db.execute("SELECT payload FROM records WHERE kind='paper_spend'")]
   if any(r['status']=='unknown' for r in rows):raise ValueError('Unresolved API usage blocks new paper spend')
   def committed(r):return Decimal(r['actual_krw'] if r['status']=='settled' else r['reserved_krw'])
   request_total=sum((committed(r) for r in rows if r['operation_id']==self.key),Decimal(0))
   daily_total=sum((committed(r) for r in rows if r['day_kst']==day),Decimal(0))
   exception=None
   for ex in self.ledger.all('paper_budget_exception'):
    used=sum(r.get('budget_exception_id')==ex['id'] for r in rows)
    if (ex['operation_id']==self.key and ex['day_kst']==day and ex['status']=='approved' and used<ex['max_calls']
      and (stage==ex['stage'] or (_check_only and stage=='preflight')) and amount<=positive(ex['max_additional_krw'])):
     exception=ex;break
   request_limit=positive(exception['per_request_krw']) if exception else positive(p['per_request_krw'])
   if request_total+amount>request_limit:raise ValueError('Paper request budget would be exceeded; return partial result, never truncate or expand budget')
   if daily_total+amount>positive(p['daily_krw']):raise ValueError('Daily paper budget would be exceeded; no next call')
   if _check_only:return {'maximum_usd':str(maximum),'reserved_krw':str(amount)}
   r={'id':uid('PS'),'operation_id':self.key,'stage':stage,'day_kst':day,'created_at':now(),'status':'reserved',
      'maximum_usd':str(maximum),'reserved_krw':str(amount),'krw_per_usd':str(rate),'actual_usd':None,'actual_krw':None}
   if exception:r['budget_exception_id']=exception['id'];r['authorized_request_limit_krw']=str(request_limit)
   self.ledger.put_in(db,'paper_spend',r)
  return r
 def check(self,maximum):return self.reserve(maximum,'preflight',_check_only=True)
 def settle(self,reservation,cost,usage=None,seconds=None):
  r=self.ledger.get('paper_spend',reservation['id'])
  if r['operation_id']!=self.key or r['status']!='reserved':raise ValueError('Reservation already settled or outside operation')
  actual=None if cost is None else Decimal(str(cost))
  if actual is not None and (not actual.is_finite() or actual<0):raise ValueError('Invalid reported API cost')
  r.update(status='unknown' if actual is None else 'settled',actual_usd=None if actual is None else str(actual),
    actual_krw=None if actual is None else str(actual*Decimal(r['krw_per_usd'])),usage=usage,duration_seconds=seconds)
  if actual is not None and actual>Decimal(r['maximum_usd']):r['status']='unknown';r['reason']='provider_cost_exceeded_reserved_bound'
  return self.ledger.put('paper_spend',r)
 def report(self):
  p=settings(self.ledger);rows=self.ledger.all('paper_spend');day=self.day()
  def total(selected):return sum((Decimal(r['actual_krw'] if r['status']=='settled' else r['reserved_krw']) for r in selected),Decimal(0))
  op=[r for r in rows if r['operation_id']==self.key];daily=[r for r in rows if r['day_kst']==day];a,b=total(op),total(daily)
  return {'policy':p,'operation_id':self.key,'day_kst':day,'request_committed_krw':str(a),'daily_committed_krw':str(b),
   'request_warning':a>=positive(p['per_request_krw'])*Decimal(p['warning_fraction']),
   'daily_warning':b>=positive(p['daily_krw'])*Decimal(p['warning_fraction']),
   'unknown_calls':sum(r['status']=='unknown' for r in rows),'calls':op,'conversion_is_budget_assumption_not_live_fx':True}


from .validation_budget import BoundedProvider
class PolicyProvider(BoundedProvider):
 def __init__(self,provider,budget,max_input_bytes=60000):
  if provider.model not in {'gpt-5.5','gpt-6.1-sol'}:raise ValueError('Configured model requires a verified policy price; never silently substitute models')
  super().__init__(provider,max_input_bytes=max_input_bytes);self.budget=budget
 def maximum(self,size):
  input_rate,output_rate={'gpt-5.5':('0.000005','0.00003'),'gpt-6.1-sol':('0.0000025','0.00001')}[self.provider.model]
  return Decimal(size+4096)*Decimal(input_rate)+Decimal(self.provider.max_output_tokens)*Decimal(output_rate)
 def preflight(self,**kw):
  size=super().preflight(**kw);self.budget.check(self.maximum(size));return size
 def json_call(self,**kw):
  from time import perf_counter
  from .telemetry import normalize_usage,estimate_cost
  size=self.preflight(**kw);r=self.budget.reserve(self.maximum(size),kw['name']);start=perf_counter()
  try:return self.provider.json_call(**kw)
  finally:
   usage=normalize_usage(getattr(self.provider,'last_usage',{}));meta=getattr(self.provider,'last_metadata',{})
   cost=estimate_cost(usage,meta.get('response_model'),service_tier=meta.get('service_tier'))['estimated_usd']
   self.budget.settle(r,cost,usage,perf_counter()-start)



def import_known_spend(ledger,source_records,provenance):
    """Idempotent migration of known historical calls; never invent missing usage."""
    added=[]
    for old in source_records:
        key='PS-import-'+old['id']
        if any(r['id']==key for r in ledger.all('paper_spend')):continue
        stamp=datetime.fromisoformat(old['created_at']);rate=Decimal('2000')
        known=old.get('actual_usd');cost=None if known is None else Decimal(known)
        r={'id':key,'operation_id':'historical-'+old['budget_id'],'stage':old['stage'],'day_kst':stamp.astimezone(timezone(timedelta(hours=9))).date().isoformat(),
           'created_at':old['created_at'],'status':'settled' if old['status']=='settled' and known is not None else 'unknown',
           'maximum_usd':old['maximum_usd'],'reserved_krw':str(Decimal(old['maximum_usd'])*rate),'krw_per_usd':str(rate),
           'actual_usd':known,'actual_krw':None if cost is None else str(cost*rate),'usage':old.get('usage'),
           'provenance':provenance,'historical_import_not_new_call':True}
        ledger.put('paper_spend',r);added.append(key)
    return {'imported_calls':len(added),'ids':added,'new_api_calls':0}
