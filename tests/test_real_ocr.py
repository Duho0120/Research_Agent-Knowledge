from pathlib import Path
import pytest
from research_knowledge.ocr_runtime import configured_ocr
from research_knowledge.extraction import extract_pdf
from research_knowledge.approval import create_request
from research_knowledge.store import digest
from research_knowledge.contracts import full_text_evidence,coverage_record


def test_real_isolated_engine_through_scanned_pdf_pipeline(store,fixture_pdf):
    runtime=Path(__file__).resolve().parents[1]/'.tools/ocr'
    if not (runtime/'Library/bin/tesseract.exe').is_file():pytest.skip('Explicit isolated OCR runtime not installed')
    req=create_request(store,origin='user',operation='analyze',question='scan extraction',reason='Real OCR integration fixture',
                       paper_sha=digest(fixture_pdf.read_bytes()),intent='Run this controlled scan through the actual installed engine')
    with configured_ocr(runtime):paper=extract_pdf(store,fixture_pdf,req['id'])
    assert paper['pages'][-1]['ocr_status']=='completed'
    assert paper['pages'][-1]['method']=='ocr'
    raw=[e for e in store.all('evidence') if e['paper_id']==paper['id'] and e['kind']=='text' and e['method']=='ocr']
    assert raw and 'SCANNED' in ' '.join(e['text'] for e in raw).upper()
    selected=full_text_evidence(store,paper['id'])
    assert any('ocr' in e['source_methods'] for e in selected)
    report=coverage_record(store,paper['id'],selected,mode='full_text',images=[])
    assert report['complete_extracted_text_supplied'] and report['ocr_blocks_fully_supplied']==len(raw)


def test_ocr_runtime_does_not_mutate_parent_environment(monkeypatch,tmp_path):
    import os
    from research_knowledge.ocr_runtime import configured_ocr
    exe=tmp_path/'Library/bin/tesseract.exe';exe.parent.mkdir(parents=True);exe.write_bytes(b'fixture')
    data=tmp_path/'share/tessdata';data.mkdir(parents=True);(data/'eng.traineddata').write_bytes(b'fixture')
    monkeypatch.setenv('TESSERACT_CMD','previous-choice');monkeypatch.delenv('TESSDATA_PREFIX',raising=False)
    with configured_ocr(tmp_path):
        assert os.environ['TESSERACT_CMD']==str(exe) and os.environ['TESSDATA_PREFIX']==str(data)
    assert os.environ['TESSERACT_CMD']=='previous-choice' and 'TESSDATA_PREFIX' not in os.environ
