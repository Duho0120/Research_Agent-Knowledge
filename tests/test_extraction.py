import pytest
from research_knowledge.approval import create_request
from research_knowledge.extraction import extract_pdf, ocr_image
from research_knowledge.store import Store, digest
from PIL import Image


def test_complete_extraction_and_dedup(store,fixture_pdf,monkeypatch):
    monkeypatch.setattr("research_knowledge.extraction.ocr_image",lambda *a,**k:{"status":"unavailable","reason":"Fixture deliberately disables OCR","words":[]})
    req=create_request(store,origin="user",operation="analyze",question="results",reason="attachment",paper_sha=digest(fixture_pdf.read_bytes()),intent="Analyze")
    p=extract_pdf(store,fixture_pdf,req["id"])
    assert p["page_count"]==5
    assert p["total_text_chars"]==p["indexed_text_chars"]>0
    assert p["evidence_counts"]["text"]>30
    assert p["evidence_counts"]["table"]>=1 and p["evidence_counts"]["figure"]>=1
    assert p["pages"][-1]["ocr_status"]=="unavailable" and p["pages"][-1]["text_status"]=="needs_ocr"
    assert p["sections"] and any(s["title"].startswith("1 Results") for s in p["sections"])
    assert store.search("FinalMarker211",paper_id=p["id"])
    assert store.search("Candidate",paper_id=p["id"])
    count=len(store.all("evidence"))
    assert extract_pdf(store,fixture_pdf,req["id"])["cached"]
    restarted=Store(store.root)
    assert len(restarted.all("paper"))==1 and len(restarted.all("evidence"))==count
    rebuilt=restarted.rebuild_index()
    assert rebuilt["stored_evidence"]==count
    assert rebuilt["indexed_evidence"]<count
    assert p["passage_stats"]["source_chars"]==p["passage_stats"]["covered_source_chars"]
    assert restarted.search("FinalMarker211")
    for e in store.all("evidence"):
        assert 1<=e["page"]<=5 and len(e["bbox"])==4
        if e["asset"]:assert (store.root/e["asset"]).is_file()


def test_ocr_missing_is_explicit(monkeypatch):
    monkeypatch.delenv("TESSERACT_CMD",raising=False)
    monkeypatch.setattr("research_knowledge.extraction.shutil.which",lambda _:None)
    assert ocr_image(Image.new("RGB",(30,30)))["status"]=="unavailable"


def test_real_ocr_adapter_with_stubbed_engine(monkeypatch,tmp_path):
    # Tests coordinate/confidence plumbing, NOT actual OCR accuracy.
    import pytesseract
    exe=tmp_path/"tesseract.exe";exe.write_bytes(b"stub")
    monkeypatch.setenv("TESSERACT_CMD",str(exe))
    monkeypatch.setattr(pytesseract,"get_languages",lambda config:["eng"])
    monkeypatch.setattr(pytesseract,"image_to_data",lambda *a,**k:{"text":["Baseline"],"conf":["92.5"],"left":[2],"top":[3],"width":[40],"height":[10],"block_num":[1],"par_num":[1],"line_num":[1]})
    result=ocr_image(Image.new("RGB",(100,100)))
    assert result["status"]=="completed" and result["words"][0]["bbox"]==[2,3,42,13]
    assert result["words"][0]["confidence"]==92.5
    assert ocr_image(Image.new("RGB",(100,100)),"eng+kor")["status"]=="unavailable"


def test_corrupt_pdf_not_recorded(store,tmp_path):
    p=tmp_path/"bad.pdf";p.write_bytes(b"not a pdf")
    r=create_request(store,origin="user",operation="analyze",question="q",reason="r",paper_sha=digest(p.read_bytes()),intent="Analyze")
    with pytest.raises(Exception):extract_pdf(store,p,r["id"])
    assert not store.all("paper")
