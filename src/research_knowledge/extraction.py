from __future__ import annotations

import csv
import io
import os
import re
import shutil
from pathlib import Path

import pymupdf as fitz
import pdfplumber
from PIL import Image

from .approval import authorize
from .store import digest, dump, now

CAPTION = re.compile(r"^(figure|fig\.|table)\s*\d+", re.I)


def ocr_image(image, language="eng", *, psm=3):
    """Return words in image coordinates; no silent empty-success fallback."""
    if psm not in {3, 6, 7, 11}:
        raise ValueError("Supported OCR segmentation modes are 3, 6, 7 and 11")
    import pytesseract
    cmd = os.getenv("TESSERACT_CMD") or shutil.which("tesseract")
    if not cmd or not Path(cmd).is_file():
        return {"status": "unavailable", "reason": "Tesseract executable not found", "words": []}
    pytesseract.pytesseract.tesseract_cmd = cmd
    try:
        available = pytesseract.get_languages(config="")
        missing = set(language.split("+")) - set(available)
        if missing:
            return {"status": "unavailable", "reason": f"Missing language packs: {sorted(missing)}", "words": []}
        data = pytesseract.image_to_data(image, lang=language, config=f"--psm {psm}", timeout=60, output_type=pytesseract.Output.DICT)
        words = []
        for i, text in enumerate(data["text"]):
            if text.strip():
                x, y = int(data["left"][i]), int(data["top"][i])
                words.append({"text": text, "confidence": float(data["conf"][i]),
                              "bbox": [x, y, x + int(data["width"][i]), y + int(data["height"][i])],
                              "line": [data["block_num"][i], data["par_num"][i], data["line_num"][i]]})
        return {"status": "completed" if words else "empty", "language": language, "psm":psm, "words": words}
    except Exception as exc:
        return {"status": "failed", "reason": f"{type(exc).__name__}: {exc}", "words": []}


def render(page, path, rect=None, scale=1.4):
    clip = fitz.Rect(rect) & page.rect if rect else page.rect
    if clip.is_empty or clip.is_infinite:
        raise ValueError("Invalid PDF region")
    # Bound raster allocation for oversized/malformed pages.
    if clip.width * clip.height * scale * scale > 20_000_000:
        scale = (20_000_000 / (clip.width * clip.height)) ** .5
    page.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=clip, alpha=False).save(path)
    return scale


def extract_pdf(store, pdf_path, request_id, *, language="eng", retry=False):
    source = Path(pdf_path)
    raw = source.read_bytes()
    sha = digest(raw)
    authorize(store, request_id, operation="analyze", paper_sha=sha)
    paper_id = "P-" + sha[:20]
    existing = next((p for p in store.all("paper") if p["sha256"] == sha), None)
    if existing and not retry:
        return dict(existing, cached=True)
    if existing and retry:
        raise ValueError("Re-extraction is not yet supported; use a fresh data directory to preserve evidence IDs")
    original_dir = store.root / "originals"
    folder = store.root / "extracted" / paper_id
    original_dir.mkdir(exist_ok=True)
    folder.mkdir(parents=True, exist_ok=True)
    original = original_dir / (paper_id + ".pdf")
    # Validate the supplied document BEFORE persisting a successful paper record.
    doc = fitz.open(stream=raw, filetype="pdf")
    if doc.is_encrypted or len(doc) == 0:
        doc.close()
        raise ValueError("Encrypted or empty PDFs are unsupported")
    original.write_bytes(raw)
    evidence, pages, sections, warnings = [], [], [], []
    section = "unclassified"

    def relative(path):
        return path.relative_to(store.root).as_posix()

    def add(kind, page_number, text, bbox, *, asset=None, method="native", quality="unverified", extra=None):
        item = {"id": f"E-{sha[:12]}-{len(evidence)+1:05}", "paper_id": paper_id,
                "kind": kind, "page": page_number, "bbox": list(bbox), "section": section,
                "text": text, "method": method, "quality": quality,
                "asset": relative(asset) if asset else None}
        item.update(extra or {})
        evidence.append(item)
        return item

    try:
        with pdfplumber.open(io.BytesIO(raw)) as plumber:
            for i, page in enumerate(doc):
                page_number = i + 1
                page_asset = folder / f"page-{page_number:03}.png"
                scale = render(page, page_asset)
                blocks = [{"bbox": list(b[:4]), "text": b[4]} for b in page.get_text("blocks", sort=True) if b[6] == 0 and b[4].strip()]
                native = "\n".join(b["text"] for b in blocks)
                bad_ratio = native.count("\ufffd") / max(1, len(native))
                # OCR for scans / damaged extraction / material image-only regions.
                image_rects = [list(info["bbox"]) for info in page.get_image_info()]
                image_area = sum(max(0, r[2]-r[0])*max(0, r[3]-r[1]) for r in image_rects)
                needs_ocr = len(native.strip()) < 80 or bad_ratio > .02 or image_area > page.rect.get_area() * .15
                ocr = {"status": "not_needed", "words": []}
                if needs_ocr:
                    with Image.open(page_asset) as image:
                        ocr = ocr_image(image, language)
                    if ocr["status"] not in {"completed", "not_needed"}:
                        warnings.append(f"p.{page_number}: OCR {ocr['status']}: {ocr.get('reason','No text recognized')}")
                method = "native"
                if (len(native.strip()) < 80 or bad_ratio > .02) and ocr["status"] == "completed":
                    grouped = {}
                    for word in ocr["words"]:
                        grouped.setdefault(tuple(word["line"]), []).append(word)
                    blocks = []
                    for words in grouped.values():
                        boxes = [w["bbox"] for w in words]
                        blocks.append({"text": " ".join(w["text"] for w in words),
                                       "bbox": [min(b[0] for b in boxes)/scale, min(b[1] for b in boxes)/scale,
                                                max(b[2] for b in boxes)/scale, max(b[3] for b in boxes)/scale]})
                    method = "ocr"
                page_text = "\n".join(b["text"] for b in blocks)
                (folder / f"page-{page_number:03}.txt").write_text(page_text, encoding="utf-8")
                (folder / f"page-{page_number:03}-ocr.json").write_text(dump(ocr), encoding="utf-8")
                page_record = {"page": page_number, "width": page.rect.width, "height": page.rect.height,
                               "native_chars": len(native), "text_chars": len(page_text),
                               "text_status": "extracted_unverified" if page_text.strip() else "needs_ocr",
                               "ocr_status": ocr["status"], "method": method, "asset": relative(page_asset),
                               "blocks": blocks}
                pages.append(page_record)
                for block in blocks:
                    text = block["text"]
                    from .passages import heading
                    detected_heading=heading(text)
                    if detected_heading:
                        section=detected_heading
                        sections.append({"title":" ".join(text.split()),"page":page_number,"bbox":block["bbox"]})
                    # No first-N clipping: all block characters have an evidence slice.
                    for offset in range(0, len(text), 1400):
                        add("text", page_number, text[offset:offset+1400], block["bbox"], method=method,
                            extra={"offset_in_block": offset})
                    for line in text.splitlines():
                        cap = CAPTION.match(line.strip())
                        if cap and not cap.group(1).lower().startswith("table"):
                            box = block["bbox"]
                            nearby = [r for r in image_rects if r[3] <= box[1]+15 and box[1]-r[3] < 350]
                            rect = max(nearby, key=lambda r:r[3]) if nearby else [0, max(0,box[1]-320), page.rect.width, max(box[3],box[1]+1)]
                            asset = folder / f"figure-{len(evidence):05}.png"
                            render(page, asset, rect)
                            add("figure", page_number, line.strip(), rect, asset=asset, quality="region_estimated",
                                extra={"caption_bbox": box, "region_method": "nearby_image" if nearby else "caption_neighborhood"})
                    if re.search(r"[=\u2211\u222b\u2202]", text) and len(text) < 1000:
                        asset = folder / f"equation-{len(evidence):05}.png"
                        render(page, asset, block["bbox"])
                        add("equation_candidate", page_number, text, block["bbox"], asset=asset, quality="candidate_only")
                if ocr["status"] == "completed" and method == "native":
                    # Retain extra OCR evidence separately; never merge duplicate words into native text.
                    words = ocr["words"]
                    for start in range(0, len(words), 120):
                        group = words[start:start+120]
                        boxes = [w["bbox"] for w in group]
                        add("ocr_supplement", page_number, " ".join(w["text"] for w in group),
                            [min(b[0] for b in boxes)/scale,min(b[1] for b in boxes)/scale,max(b[2] for b in boxes)/scale,max(b[3] for b in boxes)/scale],
                            method="ocr", quality="unverified")
                try:
                    tables = plumber.pages[i].find_tables()
                    if len(tables) > 1:
                        warnings.append(f"p.{page_number}: {len(tables)} detected table regions may include column fragments; structure requires original-page review")
                    for table in tables:
                        rows = [["" if c is None else str(c) for c in row] for row in table.extract()]
                        if not rows:
                            continue
                        asset = folder / f"table-{len(evidence):05}.png"
                        # A detector may split one scientific table into column fragments.
                        # Preserve its exact bbox, but show full-width context so units,
                        # row names and comparison values are not lost in the image.
                        asset_bbox = [0, max(0, table.bbox[1]-65), page.rect.width, min(page.rect.height, table.bbox[3]+15)]
                        render(page, asset, asset_bbox)
                        json_path = asset.with_suffix(".json")
                        json_path.write_text(dump(rows), encoding="utf-8")
                        with asset.with_suffix(".csv").open("w", encoding="utf-8-sig", newline="") as handle:
                            csv.writer(handle).writerows(rows)
                        add("table", page_number, "\n".join(" | ".join(r) for r in rows), table.bbox,
                            asset=asset, quality="structure_unverified", extra={"rows": rows, "asset_bbox": asset_bbox, "page_asset": relative(page_asset), "structure_note": "Detector output may be a fragment; compare against full page"})
                except Exception as exc:
                    warnings.append(f"p.{page_number}: table extraction failed ({type(exc).__name__})")
    finally:
        doc.close()
    from collections import Counter
    paper = {"id": paper_id, "sha256": sha, "filename": source.name,
             "original": relative(original), "created_at": now(), "request_id": request_id,
             "page_count": len(pages), "pages": pages, "sections": sections, "warnings": warnings,
             "evidence_counts": dict(Counter(e["kind"] for e in evidence)),
             "total_text_chars": sum(len(b["text"]) for p in pages for b in p["blocks"]),
             "indexed_text_chars": sum(len(e["text"]) for e in evidence if e["kind"] == "text"),
             "coverage_note": "All extracted text is indexed; OCR failures and reading order remain unverified",
             "status": "extracted_with_warnings" if warnings else "extracted_unverified"}
    (folder / "manifest.json").write_text(dump(paper), encoding="utf-8")
    from .passages import build_passages
    paper, evidence = build_passages(paper, evidence)
    (folder / "manifest.json").write_text(dump(paper), encoding="utf-8")
    store.save_paper(paper, evidence)
    return paper
