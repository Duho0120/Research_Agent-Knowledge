"""Explicitly authorized OA PDF fetch; redirects stay on public scholarly hosts."""
import json
from urllib.parse import urlsplit,quote
from urllib.request import Request,build_opener,HTTPRedirectHandler,urlopen
from .approval import authorize
from .store import uid,now,digest
ALLOWED={'arxiv.org','export.arxiv.org','aclanthology.org','proceedings.mlr.press','jmlr.org','www.jmlr.org','openreview.net'}
# Formal contact string only, required by Unpaywall's "polite pool" policy; it never
# verifies deliverability. Not a real person's address.
UNPAYWALL_EMAIL='research-agent-app@example.invalid'
def validate_url(url,*,trusted_host=False):
 p=urlsplit(url)
 if p.scheme!='https' or (not trusted_host and p.hostname not in ALLOWED) or p.username or p.password or p.port not in (None,443):
  raise ValueError('Only allowlisted HTTPS scholarly PDF hosts are supported')
 return url
class Redirects(HTTPRedirectHandler):
 def __init__(self,*,trusted_host=False):
  super().__init__();self.trusted_host=trusted_host
 def redirect_request(self,req,fp,code,msg,headers,newurl):
  validate_url(newurl,trusted_host=self.trusted_host);return super().redirect_request(req,fp,code,msg,headers,newurl)
def transport(url,*,trusted_host=False):
 with build_opener(Redirects(trusted_host=trusted_host)).open(Request(validate_url(url,trusted_host=trusted_host),headers={'User-Agent':'ResearchKnowledge/0.1'}),timeout=40) as response:
  validate_url(response.url,trusted_host=trusted_host);raw=response.read(20000001)
 return raw
def unpaywall_transport(url):
 with urlopen(Request(url,headers={'User-Agent':'ResearchKnowledge/0.1'}),timeout=15) as response:
  raw=response.read(2_000_001)
 if len(raw)>2_000_000:raise ValueError('Unpaywall response too large')
 return json.loads(raw)
def resolve_via_unpaywall(doi,*,transport=None):
 """Ask Unpaywall whether a DOI has a verified OA copy, for candidates the static
 ALLOWED-host resolver cannot place (e.g. a publisher host never seen before).
 Unpaywall is itself the verification here, so its returned PDF URL is trusted past
 the static host list -- still HTTPS-only, and still confirmed as a real PDF by
 fetch()'s content check before anything is kept."""
 value=(doi or '').strip().lower()
 if not value.startswith('10.'):return {'status':'no_supported_open_pdf','url':None}
 api_url='https://api.unpaywall.org/v2/'+quote(value,safe='')+'?email='+UNPAYWALL_EMAIL
 try:payload=(transport or unpaywall_transport)(api_url)
 except Exception:return {'status':'no_supported_open_pdf','url':None}
 if not isinstance(payload,dict) or not payload.get('is_oa'):return {'status':'no_supported_open_pdf','url':None}
 best=payload.get('best_oa_location') or {}
 pdf=best.get('url_for_pdf') or best.get('url')
 if not isinstance(pdf,str):return {'status':'no_supported_open_pdf','url':None}
 p=urlsplit(pdf)
 if p.scheme!='https' or p.username or p.password or p.port not in (None,443):return {'status':'no_supported_open_pdf','url':None}
 return {'status':'resolved','url':pdf,'version':'unpaywall_verified_oa_location'}
def fetch(store,url,request_id,*,loader=None,trusted_host=False):
 req=authorize(store,request_id,operation='search',external=True)
 if req['question']!=url:raise ValueError('PDF URL differs from approved scope')
 validate_url(url,trusted_host=trusted_host)
 if any(r.get('request_id')==request_id for r in store.all('oa_acquisition')):raise ValueError('Download already attempted; create a new request')
 r={'id':uid('OA'),'created_at':now(),'request_id':request_id,'url':url,'status':'started','full_text_read':False}
 store.put('oa_acquisition',r)
 try:
  raw=(loader or (lambda u:transport(u,trusted_host=trusted_host)))(url)
  if len(raw)>20000000 or not raw.startswith(b'%PDF-'):raise ValueError('Not a PDF or exceeds 20MB')
  import pymupdf
  with pymupdf.open(stream=raw,filetype='pdf') as doc:
   if doc.is_encrypted or not doc.page_count:raise ValueError('Encrypted or empty PDF')
  sha=digest(raw);relative='downloads/'+sha+'.pdf';path=store.root/relative;path.parent.mkdir(exist_ok=True)
  duplicate=path.exists()
  if duplicate and digest(path.read_bytes())!=sha:raise ValueError('Existing download changed')
  if not duplicate:path.write_bytes(raw)
  r.update(status='downloaded_not_read',sha256=sha,path=relative,duplicate_bytes=duplicate,version_provenance=url,
    existing_paper_id=next((p['id'] for p in store.all('paper') if p['sha256']==sha),None))
 except Exception as exc:r.update(status='failed',error_type=type(exc).__name__);raise
 finally:store.put('oa_acquisition',r)
 return r
def resolve_public_pdf(identifier):
 """Resolve repository IDs/landing URLs, never assume a DOI implies open access."""
 import re
 value=identifier.strip()
 arxiv=re.fullmatch(r'(?:https://arxiv.org/(?:abs|pdf)/|arxiv:|10\.48550/arXiv\.)(\d{4}\.\d{4,5}(?:v\d+)?)(?:\.pdf)?',value,re.I)
 if arxiv:return {'status':'resolved','url':'https://arxiv.org/pdf/'+arxiv.group(1),'version':'explicit' if 'v' in arxiv.group(1) else 'repository_current_version_not_pinned'}
 acl=re.fullmatch(r'(?:https://aclanthology.org/|10\.18653/v1/)(\d{4}\.[A-Za-z0-9-]+\.[A-Za-z0-9-]+)(?:\.pdf|/)?',value)
 if acl:return {'status':'resolved','url':'https://aclanthology.org/'+acl.group(1)+'.pdf','version':'publisher_repository_copy'}
 try:validate_url(value)
 except ValueError:return {'status':'no_supported_open_pdf','url':None,'action':'provide_public_repository_identifier_or_review_metadata_links'}
 return {'status':'resolved','url':value,'version':'exact_url_and_byte_hash_recorded'}
