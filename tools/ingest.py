"""Build the public AI RMF reading packet and regenerate its entire search index."""
import base64
import json
import os
from pathlib import Path
import re

import httpx
import pdfplumber
import pymupdf
from rapidocr_onnxruntime import RapidOCR
import numpy as np

from retrieval import ROOT, index_chunks

PAGES = [6, 9, 12, 17, 19, 21, 23, 24, 25, 39, 45, 27, 31, 34, 47]
SECTIONS = ["Executive summary", "Framing risk", "Risk tolerance", "Trustworthy AI",
            "Accuracy and robustness", "Explainability and interpretability", "Bias categories",
            "Framework effectiveness", "Core functions", "Cross-sectoral profiles", "Human-AI interaction",
            "GOVERN categories", "MAP categories", "MEASURE categories", "Attributes of the AI RMF"]
READER = ROOT / "AI-RMF-Reader.pdf"


def clean(s):
    return " ".join(re.sub(r"(?<=\w)-\s*\n(?=\w)", "", s).split())


def packet():
    with pymupdf.open(ROOT / "NIST.AI.100-1.pdf") as source, pymupdf.open() as out:
        for n in PAGES:
            if n == 47:
                original = source[n-1]
                p = out.new_page(width=original.rect.width, height=original.rect.height)
                p.insert_image(p.rect, stream=original.get_pixmap(dpi=160).tobytes("png"))
            else:
                out.insert_pdf(source, from_page=n-1, to_page=n-1)
        out.save(READER, deflate=True)


def vision(image):
    from providers import model_name
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        return ""
    url = "https://generativelanguage.googleapis.com/v1beta/models/"+model_name("gemini")+":generateContent"
    payload = {"contents":[{"parts":[{"text":"Transcribe the public document page verbatim in reading order. Preserve item numbers. No commentary."},
                {"inline_data":{"mime_type":"image/png","data":base64.b64encode(image).decode()}}]}]}
    with httpx.Client(timeout=90) as c:
        response = c.post(url, headers={"x-goog-api-key":key}, json=payload)
        if response.is_success:
            return " ".join(p.get("text","") for p in response.json()["candidates"][0]["content"]["parts"])
    return ""


def main():
    from difflib import SequenceMatcher
    packet()
    chunks, metrics = [], []
    with pymupdf.open(READER) as doc, pdfplumber.open(READER) as other, pymupdf.open(ROOT/"NIST.AI.100-1.pdf") as reference:
        for i, p in enumerate(doc):
            section = SECTIONS[i]
            raw = p.get_text()
            parsed = clean(raw)
            kind = "text"
            stats = {"page":i+1,"original_page":PAGES[i],"mupdf_words":len(parsed.split())}
            if len(parsed.split()) < 20:
                kind = "scan"
                pix = p.get_pixmap(dpi=160)
                image = np.frombuffer(pix.samples,np.uint8).reshape(pix.height,pix.width,3)
                lines,_ = RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)(image)
                ocr = " ".join(r[1] for r in (lines or []))
                try:
                    vis = vision(pix.tobytes("png"))
                except (httpx.HTTPError, KeyError, IndexError):
                    vis = ""
                gold = clean(reference[PAGES[i]-1].get_text()).casefold()
                choices = {"OCR":ocr, "vision":vis}
                matches = {k:round(SequenceMatcher(None,gold,clean(v).casefold(),autojunk=False).ratio(),4) for k,v in choices.items()}
                winner = max(matches,key=matches.get)
                parsed = clean(choices[winner])
                if not parsed:
                    raise ValueError("Scan transcription unavailable")
                stats.update(similarity=matches,selected=winner,ocr_words=len(ocr.split()),vision_words=len(vis.split()))
            elif re.search(r"Table \d+: Categories and subcategories",raw):
                kind = "table"
                native = p.find_tables().tables
                pl = other.pages[i].extract_tables()
                stats.update(mupdf_tables=len(native),plumber_tables=len(pl))
                # Borderless category tables on these pages have two columns.
                # Read each column independently so category labels cannot interrupt definitions.
                marker=re.search(r"Table \d+: Categories and subcategories",raw)
                loc=p.search_for(marker.group())[0]
                top=loc.y1+1
                split=p.rect.width*.33
                def column(x0,x1):
                    return clean(p.get_text(clip=pymupdf.Rect(x0,top,x1,p.rect.height-46),sort=True))
                parsed=column(0,split)+" "+column(split,p.rect.width)
                stats.update(native_preview=clean(raw)[-250:],plumber_words=len((other.pages[i].extract_text() or "").split()))
            else:
                stats["plumber_words"]=len((other.pages[i].extract_text() or "").split())
            words=parsed.split()
            for start in range(0,len(words),90 if kind!="table" else max(1,len(words))):
                text=" ".join(words[start:start+120]) if kind!="table" else parsed
                chunks.append(dict(source=READER.name,page=i+1,section=section,kind=kind,text=text,
                                   review="needs a person to check" if len(re.findall(r"[A-Za-z]",section))<3 else ""))
                if kind=="table" or start+120>=len(words): break
            metrics.append(stats)
    index_chunks(chunks)
    (ROOT/"parser-results.json").write_text(json.dumps(metrics,indent=2),encoding="utf8")
    print(len(chunks),"indexed chunks")


if __name__=="__main__":
    main()
