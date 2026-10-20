# OCR with PaddleOCR PP-OCRv5: image in, ordered text regions out

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List, Union

from app.models.schemas import OCRResult, TextRegion

ImageInput = Union[str, "Path", "np.ndarray"]  # noqa: F821 (np only needed for typing)


# Build the PaddleOCR engine once, on first use
@lru_cache(maxsize=1)
def _get_engine():
    from paddleocr import PaddleOCR

    return PaddleOCR(
        lang="en",
        text_detection_model_name="PP-OCRv5_mobile_det",
        text_recognition_model_name="PP-OCRv5_mobile_rec",
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=True,
    )


# Sort regions top-to-bottom, then left-to-right within a line
def _order_regions(regions: List[TextRegion]) -> List[TextRegion]:
    if not regions:
        return regions

    # Group regions into rows by height, then sort each row left to right
    heights = [r.height for r in regions if r.height > 0]
    row_tolerance = (sorted(heights)[len(heights) // 2] * 0.6) if heights else 10.0
    row_tolerance = max(row_tolerance, 5.0)

    sorted_by_y = sorted(regions, key=lambda r: r.top_y)

    rows: List[List[TextRegion]] = []
    for region in sorted_by_y:
        if rows and abs(region.top_y - rows[-1][0].top_y) <= row_tolerance:
            rows[-1].append(region)
        else:
            rows.append([region])

    ordered: List[TextRegion] = []
    for row in rows:
        ordered.extend(sorted(row, key=lambda r: r.left_x))

    return ordered


# Turn PaddleOCR's raw output into TextRegion objects
def _parse_predict_result(raw_result) -> List[TextRegion]:
    regions: List[TextRegion] = []

    for page in raw_result:
        # `page` behaves like a dict (paddlex Result object).
        texts = page.get("rec_texts", []) or []
        scores = page.get("rec_scores", []) or []
        polys = page.get("rec_polys")
        if polys is None:
            polys = page.get("rec_boxes")

        for i, text in enumerate(texts):
            text = (text or "").strip()
            if not text:
                continue
            score = float(scores[i]) if i < len(scores) else 0.0
            box = None
            if polys is not None and i < len(polys):
                try:
                    box = [[float(x), float(y)] for x, y in polys[i]]
                except (TypeError, ValueError):
                    box = None
            regions.append(TextRegion(text=text, confidence=score, box=box))

    return regions


# Run OCR on an image path or array and return regions plus joined text
def run_ocr(image: ImageInput) -> OCRResult:
    if isinstance(image, (str, Path)):
        path = Path(image)
        if not path.exists():
            raise FileNotFoundError(f"Image not found: {image}")
        image = str(path)

    engine = _get_engine()

    try:
        raw_result = engine.predict(image)
    except Exception as exc:  # pragma: no cover - depends on paddleocr internals
        raise ValueError(f"OCR failed on the provided image: {exc}") from exc

    regions = _parse_predict_result(raw_result)
    ordered = _order_regions(regions)
    raw_text = "\n".join(region.text for region in ordered)

    return OCRResult(regions=ordered, raw_text=raw_text)
