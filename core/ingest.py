# core/ingest.py
from __future__ import annotations
import io
import re
from typing import List

# PDF -> TEXT 
def pdf_to_text(pdf_bytes: bytes) -> str:
    if not pdf_bytes:
        return ""
    text = ""

    # Try PyMuPDF (fitz)
    try:
        import fitz  # PyMuPDF
        with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
            parts = []
            for page in doc:
                parts.append(page.get_text("text"))
            text = "\n".join(parts)
    except Exception:
        # Fallback to pdfminer.six
        try:
            from pdfminer.high_level import extract_text
            with io.BytesIO(pdf_bytes) as fh:
                text = extract_text(fh) or ""
        except Exception:
            text = ""

    # Basic cleanup
    return re.sub(r"[ \t]+", " ", text).strip()


# IMAGE (PNG/JPG) -> TEXT via Tesseract OCR 
def ocr_image_bytes(image_bytes: bytes) -> str:
    """
    OCR an image (bytes) to text using pytesseract + Pillow.
    NOTE: Requires the Tesseract executable installed on the system.
    """
    if not image_bytes:
        return ""

    try:
        from PIL import Image, ImageOps, ImageFilter
        import pytesseract
    except Exception as e:
        raise ImportError(
            "OCR requires Pillow and pytesseract. "
            "Install with: pip install pillow pytesseract"
        ) from e

    # Load image
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")

    # Light pre-processing can help OCR
    img = ImageOps.autocontrast(img)
    img = img.filter(ImageFilter.SHARPEN)

    try:
        text = pytesseract.image_to_string(img)
    except pytesseract.TesseractNotFoundError as e:
        raise RuntimeError(
            "Tesseract OCR engine not found. "
            "Install it from https://github.com/tesseract-ocr/tesseract "
            "and ensure 'tesseract' is on your system PATH."
        ) from e

    return text.strip()


#  Extract task-like lines from PDF text 
DAY_WORDS = r"(?:today|tomorrow|tmrw|tonight|morning|noon|afternoon|evening|night|midnight)"
DOW       = r"(?:mon(?:day)?|tue(?:sday)?|wed(?:nesday)?|thu(?:rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?)"
MONTHS    = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
TIME      = r"(?:\b[01]?\d|2[0-3])(?::[0-5]\d)?\s?(?:am|pm)?\b"
DATE      = r"(?:\b\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?\b|\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}\s+"+MONTHS+r"\b|\b"+MONTHS+r"\s+\d{1,2}\b)"
KEY_VERBS = r"(?:submit|send|email|meet|meeting|call|review|draft|standup|pickup|pick\s+up|appointment|report|deadline|pay|buy|book|schedule|upload|deliver|finish|complete)"

DATE_LIKE = re.compile("|".join([DAY_WORDS, DOW, MONTHS, TIME, DATE]), re.IGNORECASE)
VERB_LIKE = re.compile(KEY_VERBS, re.IGNORECASE)
BULLET_PREFIX = re.compile(r"^\s*(?:[-–—•*+>]|[0-9]+[.)])\s*")
CONDENSE_WS   = re.compile(r"\s+")

def _clean_line(s: str) -> str:
    s = s.strip()
    s = BULLET_PREFIX.sub("", s)
    s = CONDENSE_WS.sub(" ", s)
    return s.strip(" .;:-\t")

def _split_paragraphs(text: str) -> list[str]:
    lines = []
    for chunk in text.splitlines():
        chunk = _clean_line(chunk)
        if not chunk:
            continue
        if len(chunk) > 140:
            parts = re.split(r"(?<=[.?!;])\s+|\s+\u2022\s+|\s+-\s+", chunk)
            for p in parts:
                p = _clean_line(p)
                if p:
                    lines.append(p)
        else:
            lines.append(chunk)
    return lines

def extract_task_candidates_from_pdf_text(text: str, max_items: int = 200) -> List[str]:
    if not text:
        return []
    candidates: List[str] = []
    seen = set()

    for line in _split_paragraphs(text):
        if not (6 <= len(line) <= 240):
            continue
        lo = line.lower()
        if lo in {"text", "note", "notes", "agenda", "table of contents"}:
            continue
        has_dt   = bool(DATE_LIKE.search(line))
        has_verb = bool(VERB_LIKE.search(line))
        if not (has_dt or has_verb):
            continue
        if lo not in seen:
            seen.add(lo)
            candidates.append(line)
            if len(candidates) >= max_items:
                break
    return candidates
