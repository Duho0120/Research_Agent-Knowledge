import io
import pytest
import pymupdf as fitz
from PIL import Image, ImageDraw
from research_knowledge.store import Store, digest
from research_knowledge.approval import create_request

def qualify_fixture_source(store,paper_id):
    """Explicit synthetic publication identity, never evidence of a real paper."""
    from research_knowledge.source_policy import record_assessment
    e=next(e for e in store.all('evidence') if e['paper_id']==paper_id and e['kind']=='text' and e['page']==1)
    return record_assessment(store,paper_id,{'material_type':'journal_article','title':'Synthetic fixture paper','authors':['Fixture Author'],
        'venue':'Synthetic fixture venue','identity_locator':'https://example.invalid/synthetic-paper','reason':'Synthetic source identity for offline contract tests only',
        'peer_review_status':'reported_published_not_independently_audited','citations':[{'evidence_id':e['id'],'quote':e['text']}]},note='Synthetic trusted-review fixture; not a real publication claim')

def fixture_trial_value(e,observation='O1',worth=True):
    from research_knowledge.trial_value import CHECKS
    return {'decision':'worth_testing' if worth else 'not_worth_testing','checks':{k:worth for k in CHECKS},
        **{k:'Synthetic '+k+'; no measured improvement claimed' for k in ('problem_connection','information_gain','baseline_and_simpler','prior_attempts','cost_and_feasibility','risks_and_counterevidence','success_and_stop','reason')},
        'blocking_reasons':[] if worth else ['Synthetic transfer is not ready'],
        'citations':[{'evidence_id':e['id'],'quote':e['text']}],'observation_uses':[{'observation_id':observation,'reason':'Explicit synthetic history comparison'}]}


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path/"data")


@pytest.fixture
def context():
    return {"experiment_id":"trial-test", "question":"experimental results baseline accuracy", "objective":"Reduce error", "validation":"fixed split"}


@pytest.fixture
def seeded(store,context):
    sha=digest(b"fixture paper")
    paper={"id":"P-fixture","sha256":sha,"filename":"fixture.pdf","original":"originals/P-fixture.pdf",
           "request_id":"fixture","created_at":"fixture","page_count":1,"pages":[],"sections":[],"warnings":[],
           "evidence_counts":{"text":1},"total_text_chars":100,"indexed_text_chars":100,"status":"extracted_unverified"}
    evidence={"id":"E-fixture","paper_id":paper["id"],"kind":"text","page":1,"bbox":[0,0,10,10],
              "section":"results","text":"The experimental results compare baseline accuracy under a fixed validation split.",
              "method":"native","quality":"unverified","asset":None}
    store.save_paper(paper,[evidence])
    qualify_fixture_source(store,paper['id'])
    req=create_request(store,origin="user",operation="analyze",question=context["question"],reason="User test",paper_sha=sha,
                       intent="Analyze this attachment",external=True,model="test-model",max_calls=2,max_images=1)
    return paper,evidence,req


@pytest.fixture(scope="session")
def fixture_pdf(tmp_path_factory):
    path=tmp_path_factory.mktemp("pdf-fixture")/"fixture.pdf"
    doc=fitz.open()
    for page_number in range(3):
        p=doc.new_page()
        for row in range(12):
            text=(f"{row+1} Results" if row==0 else f"Experimental results baseline accuracy page {page_number+1} block {row}. FinalMarker{page_number}{row}")
            p.insert_text((40,40+row*50),text,fontsize=9)
    p=doc.new_page()
    for x in [40,200,360]:
        p.draw_line((x,80),(x,180))
    for y in [80,110,145,180]:
        p.draw_line((40,y),(360,y))
    p.insert_text((50,100),"Method");p.insert_text((210,100),"Accuracy")
    p.insert_text((50,130),"Baseline");p.insert_text((210,130),"0.80")
    p.insert_text((50,165),"Candidate");p.insert_text((210,165),"0.82")
    p.insert_text((40,210),"Table 1: Experimental results baseline accuracy")
    p.draw_rect(fitz.Rect(50,260,350,370),color=(0,0,1))
    p.insert_text((60,310),"Input -> Model -> Output")
    p.insert_text((40,390),"Figure 1: Experimental pipeline")
    p=doc.new_page()
    image=Image.new("RGB",(900,1100),"white")
    draw=ImageDraw.Draw(image)
    draw.text((80,100),"SCANNED PAGE: OCR REQUIRED",fill="black",font_size=30)
    data=io.BytesIO();image.save(data,format="PNG")
    p.insert_image(p.rect,stream=data.getvalue())
    doc.save(path);doc.close()
    return path


def fixture_wire_citations(output,payload):
 from copy import deepcopy
 rows=payload.get('citation_span_catalog')
 if rows is None:return output
 def walk(v):
  if isinstance(v,list):return [walk(x) for x in v]
  if not isinstance(v,dict):return v
  if 'evidence_id' in v and 'quote' in v:
   candidates=[r for r in rows if r['evidence_id']==v['evidence_id']]
   # Deliberate bad-quote fixtures stay invalid; never sanitize a negative test.
   evidence=payload.get('paper_evidence',payload.get('front_matter',[]))
   texts={e['id']:e['text'] for e in evidence}
   source=''.join(r.get('quote',texts.get(r['evidence_id'],'')) for r in candidates)
   if not candidates or ' '.join(v['quote'].split()) not in ' '.join(source.split()):return deepcopy(v)
   row=candidates[0]
   return {**{k:walk(x) for k,x in v.items() if k!='quote'},'source_span_id':row['source_span_id']}
  return {k:walk(x) for k,x in v.items()}
 return walk(deepcopy(output))


def explicit_axis_scope(store,project_id,experiment_id='fixture',revision='state-confirmed-v1',baseline='synthetic-model-v1'):
    from research_knowledge import axis_scope as ax
    head=ax.active(store,project_id,experiment_id)
    if head:return ax.checked(store,head['scope_id'])
    return ax.register(store,spec={'project_id':project_id,'experiment_id':experiment_id,'experiment_revision':revision,
        'baseline_revision':baseline,'provenance':'synthetic://fixture','current_axis':{'id':'fixture-axis','label':'Synthetic current axis','rationale':'Contract fixture only'},
        'search_mode':'support_current_axis','elements':[{'id':'candidate','description':'One logical candidate element','value':'baseline'},
          {'id':'data','description':'Fixed data/evaluation element','value':'fixed'}],'allowed_targets':['candidate'],'fixed_elements':['data']})
