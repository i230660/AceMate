from __future__ import annotations

import io

import pymupdf
import pytest
from PIL import Image

from app.models.schemas import OCRResult
from app.ocr import pdf_service
from app.preprocessing.text_cleaner import clean_text


@pytest.fixture(autouse=True)
def _fake_ocr(monkeypatch):
    # PaddleOCR is slow, so images and scanned pages "read" as a fixed string
    monkeypatch.setattr(pdf_service, "run_ocr", lambda image: OCRResult(regions=[], raw_text="Sun\nRain"))


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (200, 120), "white").save(buf, format="PNG")
    return buf.getvalue()


def _sample_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "The Water Cycle", fontsize=20)
    page.insert_text((72, 110), "Water moves between the sea, the air and the land.", fontsize=11)
    page.insert_text((72, 140), "Key Terms", fontsize=11, fontname="hebo")
    page.insert_text((72, 160), "• Evaporation turns water into vapour.", fontsize=11)
    page.insert_text((72, 176), "▪ Condensation forms clouds.", fontsize=11)
    # A ruled 2x3 table
    cells = [["Stage", "What happens"], ["Evaporation", "Heat lifts water up"], ["Rain", "Water falls back down"]]
    for r, row in enumerate(cells):
        for c, text in enumerate(row):
            rect = pymupdf.Rect(72 + c * 200, 200 + r * 24, 272 + c * 200, 224 + r * 24)
            page.draw_rect(rect, color=(0, 0, 0), width=0.8)
            page.insert_text((rect.x0 + 4, rect.y0 + 16), text, fontsize=11)
    page.insert_image(pymupdf.Rect(72, 320, 272, 440), stream=_png())
    doc.new_page()  # blank: treated as a scanned page and OCR'd whole
    return doc.tobytes()


def test_pdf_keeps_headings_lists_tables_and_image_text():
    text = pdf_service.run_pdf(_sample_pdf()).raw_text
    lines = text.split("\n")

    assert "\nThe Water Cycle\n" in f"\n{text}"
    assert "\nKey Terms\n" in text
    assert "- Evaporation turns water into vapour." in lines
    assert "- Condensation forms clouds." in lines
    assert "Stage\tWhat happens" in lines
    assert "Evaporation\tHeat lifts water up" in lines
    assert "Image text: Sun Rain" in lines
    assert text.rstrip().endswith("Sun\nRain")  # the scanned page
    # Reading order: heading, body, table, image
    assert text.index("The Water Cycle") < text.index("Water moves") < text.index("Stage") < text.index("Image text")

    cleaned = clean_text(text)
    assert "Evaporation\tHeat lifts water up" in cleaned  # tables survive cleaning
    assert "- Condensation forms clouds." in cleaned


def test_bad_pdf_raises_value_error():
    with pytest.raises(ValueError):
        pdf_service.run_pdf(b"not a pdf")
