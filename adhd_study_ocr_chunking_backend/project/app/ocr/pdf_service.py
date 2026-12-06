# PDF in, text the cleaner and chunker understand out: headings, lists, tables and image text

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import List, Tuple, Union

import numpy as np

from app.models.schemas import OCRResult
from app.ocr.ocr_service import run_ocr
from app.preprocessing.text_cleaner import CELL_SEP

MAX_PAGES = 100  # OCR is slow, so a huge upload can't tie up the server
_OCR_DPI = 200
_SCANNED_PAGE_CHARS = 20  # a page with less real text than this is a scan
_HEADING_SIZE_RATIO = 1.15  # text this much bigger than body text is a heading
_HEADING_MAX_WORDS = 15
_MIN_IMAGE_SIDE = 60  # points; smaller images are icons and logos
_BOLD = 16  # PyMuPDF span flag

# Bullet glyphs the cleaner would strip as junk ("▪" "●" Wingdings "")
_BULLET = re.compile(r"^\s*[•●○◦▪■□▫◆◇►▸➢➤✓✔·]\s*")

Item = Tuple[float, float, str]  # (top, left, text)


# Render a page region and OCR it
def _ocr_clip(page, clip=None) -> str:
    pix = page.get_pixmap(dpi=_OCR_DPI, clip=clip, alpha=False)
    rgb = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    try:
        return run_ocr(np.ascontiguousarray(rgb[:, :, ::-1])).raw_text  # PaddleOCR wants BGR
    except ValueError:
        return ""


# Most common span size, weighted by characters: the body text size
def _body_size(doc) -> float:
    sizes: Counter = Counter()
    for page in doc:
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                for span in line["spans"]:
                    sizes[round(span["size"], 1)] += len(span["text"].strip())
    return sizes.most_common(1)[0][0] if sizes else 0.0


# One table as tab-separated rows
def _table_text(table) -> str:
    rows = []
    for row in table.extract():
        cells = [" ".join((cell or "").split()) for cell in row]
        if any(cells):
            rows.append(CELL_SEP.join(cells))
    return "\n".join(rows)


# True when the centre of rect falls in one of boxes
def _inside(rect, boxes) -> bool:
    centre = ((rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2)
    return any(box.contains(centre) for box in boxes)


# A text block's lines, with headings set apart and bullets as "- "
def _block_text(block, body_size: float) -> str:
    out: List[str] = []
    pending_bullet = False  # a bullet glyph laid out on its own line
    for line in block["lines"]:
        spans = [s for s in line["spans"] if s["text"].strip()]
        if not spans:
            continue
        text = "".join(s["text"] for s in line["spans"]).strip()
        text, bullets = _BULLET.subn("- ", text)
        if text == "-" and bullets:
            pending_bullet = True
            continue
        if pending_bullet:
            text, bullets, pending_bullet = f"- {text}", 1, False
        size = max(s["size"] for s in spans)
        bold = all(s["flags"] & _BOLD for s in spans)
        short = len(text.split()) <= _HEADING_MAX_WORDS and not text.endswith((".", ",", ";"))
        if not bullets and short and (size >= body_size * _HEADING_SIZE_RATIO or bold):
            out.append(f"\n{text}\n")  # blank lines around it mark a heading for the cleaner
        else:
            out.append(text)
    return "\n".join(out).strip("\n")


# Everything on one page, top to bottom
def _page_items(page, body_size: float) -> List[Item]:
    if len(page.get_text().strip()) < _SCANNED_PAGE_CHARS:
        return [(0.0, 0.0, _ocr_clip(page))]

    items: List[Item] = []
    tables = list(page.find_tables().tables)
    table_boxes = [page.rect & table.bbox for table in tables]
    for table, box in zip(tables, table_boxes):
        items.append((box.y0, box.x0, _table_text(table)))

    for block in page.get_text("dict", sort=True)["blocks"]:
        if block["type"] != 0:
            continue
        rect = page.rect & block["bbox"]
        if not _inside(rect, table_boxes):
            items.append((rect.y0, rect.x0, _block_text(block, body_size)))

    # Raster images (photos, scanned diagrams, screenshots) hold text the PDF doesn't
    for info in page.get_image_info():
        rect = page.rect & info["bbox"]
        if rect.width < _MIN_IMAGE_SIDE or rect.height < _MIN_IMAGE_SIDE or _inside(rect, table_boxes):
            continue
        text = " ".join(_ocr_clip(page, rect).split("\n")).strip()
        if text:
            items.append((rect.y0, rect.x0, f"Image text: {text}"))

    # ponytail: sorts by position, so a two-column page reads row by row; add column detection if it bites
    return sorted(items, key=lambda item: (round(item[0]), item[1]))


# Extract a PDF's text in reading order
def run_pdf(pdf: Union[str, Path, bytes]) -> OCRResult:
    import pymupdf

    if not isinstance(pdf, bytes):
        pdf = Path(pdf).read_bytes()  # no open file handle, so callers can delete the file
    try:
        doc = pymupdf.open(stream=pdf, filetype="pdf")
    except Exception as exc:
        raise ValueError(f"Could not open the PDF: {exc}") from exc

    with doc:
        if doc.needs_pass:
            raise ValueError("The PDF is password-protected.")
        if doc.page_count > MAX_PAGES:
            raise ValueError(f"The PDF has {doc.page_count} pages; the limit is {MAX_PAGES}.")
        body_size = _body_size(doc)
        pages = ["\n\n".join(text for _, _, text in _page_items(page, body_size) if text.strip())
                 for page in doc]

    return OCRResult(regions=[], raw_text="\n\n".join(p for p in pages if p.strip()))
