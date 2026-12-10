"""Real OCR checks: controlled scan ground truth and a real paper's rendered pages."""
from pathlib import Path
import json, time, unicodedata, re
from PIL import Image,ImageDraw,ImageFont
from research_knowledge.ocr_runtime import configured_ocr
from research_knowledge.extraction import ocr_image
from research_knowledge.store import dump
root=Path(__file__).resolve().parents[1];out=root/'output/ocr-real-20261027';out.mkdir(parents=True,exist_ok=True)
rows=[]
with configured_ocr(root/'.tools/ocr') as runtime:
    for name,truth,language,fontfile in [
        ('english','Validation baseline RMSLE 0.3735','eng','arial.ttf'),
        ('korean','논문 분석 검증 결과 0.3735','kor+eng','malgun.ttf'),
    ]:
        image=Image.new('RGB',(1500,260),'white');draw=ImageDraw.Draw(image)
        draw.text((45,70),truth,fill='black',font=ImageFont.truetype('C:/Windows/Fonts/'+fontfile,44))
        image.save(out/(name+'.png'));start=time.perf_counter();result=ocr_image(image,language,psm=7)
        text=' '.join(x['text'] for x in result['words'])
        match=' '.join(text.split())==' '.join(truth.split())
        row={'case':name,'status':result['status'],'ground_truth':truth,'recognized':text,'exact_after_whitespace_normalization':match,
             'elapsed_seconds':round(time.perf_counter()-start,4),'psm':7,'words':result['words']}
        rows.append(row)
    for page in (6,10,16):
        path=root/f'data/bike-live-20261027/extracted/P-517963a38751bc37b329/page-{page:03}.png'
        start=time.perf_counter()
        with Image.open(path) as image:result=ocr_image(image,'eng')
        text=' '.join(x['text'] for x in result['words'])
        row={'case':'real_paper_raster','pdf_page':page,'status':result['status'],'recognized':text,
             'elapsed_seconds':round(time.perf_counter()-start,4),'word_count':len(result['words']),
             'note':'Independent engine run on rendered original page; word count is not accuracy. Equations not validated.'}
        if page==6:
            reference='Training and test sets for different cross-validation procedures for an embedded time series.'
            row['manually_transcribed_caption_reference']=reference
            row['caption_present']=' '.join(reference.lower().split()) in ' '.join(text.lower().split())
        if page==10:
            reference='The green dots represent future data not available at the time of model building.'
            row['manually_transcribed_caption_reference']=reference
            row['caption_present']=' '.join(reference.lower().split()) in ' '.join(text.lower().split())
        if page==16:
            reference='purely autoregressive models are used'
            row['source_phrase_reference']=reference
            row['phrase_present']=reference in text.lower()
        rows.append(row)
result={'runtime':runtime,'cases':rows,'limitations':['Two clean synthetic single-line scans with psm=7 do not establish general OCR accuracy. Korean default psm=3 originally returned empty; preserved in first-run-results.json.','Only selected captions/phrase spot checked on real pages.','Mathematical notation, low resolution and rotated scans remain unvalidated.']}
(out/'results.json').write_text(dump(result),encoding='utf-8')
print(dump({'cases':[{k:v for k,v in r.items() if k not in {'words','recognized'}} for r in rows],'report':str(out/'results.json')}))
