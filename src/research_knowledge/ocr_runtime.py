"""Explicit process-local OCR runtime selection; no system installation or PATH changes."""
from contextlib import contextmanager
from pathlib import Path
import os


@contextmanager
def configured_ocr(root):
    root=Path(root).resolve()
    exe=root/'Library/bin/tesseract.exe'
    data=root/'share/tessdata'
    if not exe.is_file() or not (data/'eng.traineddata').is_file():
        raise ValueError('OCR runtime requires Tesseract executable and English language data')
    keys={'TESSERACT_CMD':str(exe),'TESSDATA_PREFIX':str(data)}
    old={k:os.environ.get(k) for k in keys}
    try:
        os.environ.update(keys)
        yield {'executable':str(exe),'tessdata':str(data),'source':'explicit_isolated_runtime'}
    finally:
        for key,value in old.items():
            if value is None:os.environ.pop(key,None)
            else:os.environ[key]=value
