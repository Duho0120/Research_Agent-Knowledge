import pytest
from research_knowledge.spending import Budget
from research_knowledge.acquisition import fetch,validate_url
from research_knowledge.approval import create_request
from research_knowledge.semantic import embed,cosine,chunks,hybrid_search
from research_knowledge.round_memory import bind_knowledge
from types import SimpleNamespace as N

def test_budget_prevents_overspend_and_unknown_blocks(store):
 b=Budget(store,limit='0.20');r=b.reserve('.15','test')
 with pytest.raises(ValueError):b.reserve('.10','test')
 b.settle(r,None)
 with pytest.raises(ValueError):b.reserve('.01','test')
 assert b.report()['unknown_calls']==1

def test_settled_cost_releases_reserved_remainder(store):
 b=Budget(store,limit='.20');r=b.reserve('.19','test');b.settle(r,'.01');b.reserve('.19','test')
 assert b.report()['known_actual_usd']=='0.01'

@pytest.mark.parametrize('url',['http://arxiv.org/x','https://localhost/x','https://arxiv.org.evil.test/x','https://user:pass@arxiv.org/x','https://arxiv.org:8443/x'])
def test_non_public_url_rejected(url):
 with pytest.raises(ValueError):validate_url(url)

def test_trusted_host_still_enforces_scheme_and_userinfo():
 assert validate_url('https://library.imaging.org/x.pdf',trusted_host=True)=='https://library.imaging.org/x.pdf'
 with pytest.raises(ValueError):validate_url('http://library.imaging.org/x.pdf',trusted_host=True)
 with pytest.raises(ValueError):validate_url('https://user:pass@library.imaging.org/x.pdf',trusted_host=True)
 with pytest.raises(ValueError):validate_url('https://library.imaging.org/x.pdf',trusted_host=False)

def test_approved_download_pdf_validation_dedup_and_no_automatic_read(store,fixture_pdf):
 url='https://aclanthology.org/test.pdf'
 def request():return create_request(store,origin='user',operation='search',question=url,reason='Fixture',external=True,model='public-pdf',intent='Download public PDF')
 a=fetch(store,url,request()['id'],loader=lambda u:fixture_pdf.read_bytes());b=fetch(store,url,request()['id'],loader=lambda u:fixture_pdf.read_bytes())
 assert a['sha256']==b['sha256'] and b['duplicate_bytes'] and not a['full_text_read']
 with pytest.raises(ValueError):fetch(store,url,request()['id'],loader=lambda u:b'<html>not pdf</html>')
 r=create_request(store,origin='agent',operation='search',question=url,reason='Fixture',external=True,model='public-pdf')
 with pytest.raises(PermissionError):fetch(store,url,r['id'],loader=lambda u:pytest.fail('Pending must not fetch'))

class Embeddings:
 def __init__(self):self.calls=0;self.embeddings=self
 def create(self,**kw):
  self.calls+=1
  return N(model='text-embedding-3-small',usage=N(model_dump=lambda:{'total_tokens':100,'prompt_tokens':100}),
    data=[N(index=i,embedding=[1.,0.] if 'control' in text or 'cause' in text else [0.,1.]) for i,text in enumerate(kw['input'])])

def test_embeddings_cache_chunks_and_project_isolation(store):
 c=Embeddings();b=Budget(store);assert ''.join(chunks('한글'*5000))=='한글'*5000
 a=embed(store,['control'],client=c,budget=b);embed(store,['control'],client=c,budget=b)
 assert c.calls==1 and cosine(a[0],a[0])==1
 assert hybrid_search(store,'other','cause',client=c,budget=b)==[] and c.calls==1

def test_hybrid_retrieval_returns_current_sources_and_reuses_cache(store):
 c=Embeddings();b=Budget(store)
 r={'id':'OBS','status':'recorded','experiment_id':'prior','observation':'control comparison','metrics':{},'conditions':{},'verification':'synthetic','source_provenance':'fixture'}
 store.put('experiment_memory',r);bind_knowledge(store,'P','experiment_memory','OBS')
 hits=hybrid_search(store,'P','cause',client=c,budget=b);calls=c.calls
 assert hits[0]['source_id']=='OBS' and hits[0]['semantic_score']==1
 hybrid_search(store,'P','cause',client=c,budget=b);assert c.calls==calls
 r['status']='failed';store.put('experiment_memory',r)
 assert hybrid_search(store,'P','cause',client=c,budget=b)==[]

def test_supported_identifier_resolution_is_not_arbitrary_doi_claim():
 from research_knowledge.acquisition import resolve_public_pdf
 assert resolve_public_pdf('10.18653/v1/2023.emnlp-main.398')['url']=='https://aclanthology.org/2023.emnlp-main.398.pdf'
 assert resolve_public_pdf('https://arxiv.org/abs/2310.04408v1')['url'].endswith('2310.04408v1')
 assert resolve_public_pdf('10.9999/unknown')['status']=='no_supported_open_pdf'

def test_unpaywall_resolution_requires_is_oa_and_https_pdf_location():
 from research_knowledge.acquisition import resolve_via_unpaywall
 hit=lambda url:{'is_oa':True,'best_oa_location':{'url_for_pdf':'https://library.imaging.org/admin/apis/public/api/ist/website/downloadArticle/ei/33/8/art00006'}}
 r=resolve_via_unpaywall('10.2352/ISSN.2470-1173.2021.8.IQSP-139',transport=hit)
 assert r['status']=='resolved' and r['url'].startswith('https://library.imaging.org/')
 assert resolve_via_unpaywall('10.2352/x',transport=lambda url:{'is_oa':False})['status']=='no_supported_open_pdf'
 assert resolve_via_unpaywall('10.2352/x',transport=lambda url:{'is_oa':True,'best_oa_location':{'url_for_pdf':'http://insecure.test/x.pdf'}})['status']=='no_supported_open_pdf'
 assert resolve_via_unpaywall('not-a-doi',transport=lambda url:pytest.fail('must not call out without a DOI'))['status']=='no_supported_open_pdf'
 assert resolve_via_unpaywall('10.2352/x',transport=lambda url:(_ for _ in ()).throw(OSError('network down')))['status']=='no_supported_open_pdf'

def test_pdf_options_falls_back_to_unpaywall_and_records_free_usage(store):
 from research_knowledge import search_workflow as sw
 from research_knowledge.approval import create_request
 req=create_request(store,origin='user',operation='search',question='10.2352/ISSN.2470-1173.2021.8.IQSP-139',reason='Fixture',external=True,model='public-pdf',intent='Fixture')
 c={'doi':'10.2352/ISSN.2470-1173.2021.8.IQSP-139','landing_url':'','public_pdf_links':[]}
 assert sw.pdf_options(c)==[]
 import research_knowledge.acquisition as acq
 hit=lambda url:{'is_oa':True,'best_oa_location':{'url_for_pdf':'https://library.imaging.org/x.pdf'}}
 real=acq.unpaywall_transport
 try:
  acq.unpaywall_transport=hit
  urls=sw.pdf_options(c,try_unpaywall=True,store=store,request_id=req['id'])
 finally:
  acq.unpaywall_transport=real
 assert urls==[('https://library.imaging.org/x.pdf',True)]
 usage=[r for r in store.all('usage') if r.get('provider')=='unpaywall']
 assert usage and usage[0]['status']=='completed' and usage[0]['cost']['estimated_usd']=='0'

def test_existing_semantic_context_can_feed_need_without_retrieval_or_generation(store,seeded):
 from research_knowledge.questioning import prepare_questions
 from research_knowledge.need_workflow import prepare_need
 from research_knowledge.semantic import prepare_semantic_context
 from research_knowledge.round_memory import bind_knowledge
 p,e,_=seeded
 r={'id':'OBS','status':'recorded','experiment_id':'prior','observation':'control comparison','metrics':{},'conditions':{},'verification':'synthetic','source_provenance':'fixture'}
 store.put('experiment_memory',r);bind_knowledge(store,'P','experiment_memory','OBS')
 snapshot={'project_id':'P','round_id':'next','experiment_id':'test','objective':'Understand comparison','current_axis':'unknown','success_criterion':'Clear conditions','provenance':'synthetic',
 'constraints':['No execution'],'observations':[],'gaps':[{'id':'G','kind':'knowledge','unknown':'method conditions','decision':'Compare choices','why_now':'Need context','observation_ids':[],'alternatives':['Keep'],'required_context':[]}]}
 q=prepare_questions(store,snapshot);client=Embeddings();budget=Budget(store)
 rc=prepare_semantic_context(store,'P','next','cause',snapshot['constraints'],client=client,budget=budget)
 calls=client.calls
 n=prepare_need(store,questions_id=q['id'],question_id='Q-G',snapshot=snapshot,query='cause',required_aspects=['conditions'],round_context_id=rc['id'])
 assert n['round_context_id']==rc['id'] and client.calls==calls and n['provider_calls']==0
 with pytest.raises(ValueError):prepare_need(store,questions_id=q['id'],question_id='Q-G',snapshot=snapshot,query='different',required_aspects=['conditions'],round_context_id=rc['id'])
