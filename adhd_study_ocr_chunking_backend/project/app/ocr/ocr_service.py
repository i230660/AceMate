"""
OCR service built on PaddleOCR's PP-OCRv5 pipeline.

Conceptually:
    image -> OCR -> detected regions (text + confidence + box) -> ordered text

This module is deliberately self-contained and reusable independently of the
chunking system: it only knows about images and text regions, nothing about
chunks or embeddings.

Notes on the API used
----------------------
PaddleOCR's modern (3.x) Python API exposes a single `PaddleOCR` pipeline
object with a `.predict(...)` method (the older `.ocr(img, cls=True)` call
is deprecated). `.predict()` returns a list of dict-like results per image,
each containing (among other things):
    - "rec_texts":  list[str]           recognized text per region
    - "rec_scores": list[float]         confidence per region
    - "rec_polys" / "rec_boxes": the detected quadrilateral / box per region

By default PaddleOCR 3.x already ships PP-OCRv5 as its detection+recognition
models; we pass the model names explicitly so the pipeline is unambiguous
about which generation of models it is using, per the project spec.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List, Union

from app.models.schemas import OCRResult, TextRegion

ImageInput = Union[str, "Path", "np.ndarray"]  # noqa: F821 (np only needed for typing)


@lru_cache(maxsize=1)
def _get_engine():
    """
    Lazily construct and cache the PaddleOCR pipeline.

    Lazy + cached because loading PP-OCRv5's detection/recognition/
    orientation models is relatively expensive (multi-second) and should
    only happen once per process, and only when OCR is actually used (so
    importing this module doesn't require paddleocr to be installed for
    code paths, like tests, that don't touch OCR).
    """
    from paddleocr import PaddleOCR

    return PaddleOCR(
        lang="en",
        text_detection_model_name="PP-OCRv5_mobile_det",
        text_recognition_model_name="PP-OCRv5_mobile_rec",
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=True,
    )


def _order_regions(regions: List[TextRegion]) -> List[TextRegion]:
    """
    Sort detected regions into a reasonable reading order: top-to-bottom,
    then left-to-right within lines that sit roughly at the same height.

    PaddleOCR's own detection order is usually close to reading order
    already, but worksheets with multi-column layouts or slightly rotated
    scans can come back out of order, so we re-sort defensively using the
    boxes' coordinates.
    """
    if not regions:
        return regions

    # Group into rows using a tolerance based on the median region height,
    # then sort each row left-to-right.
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


def _parse_predict_result(raw_result) -> List[TextRegion]:
    """Turn PaddleOCR's raw `.predict()` output into a list of TextRegion."""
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


def run_ocr(image: ImageInput) -> OCRResult:
    """
    Run OCR on an image file path (str/Path) or an in-memory numpy array.

    Returns
    -------
    OCRResult with each detected region (text, confidence, box) plus the
    regions joined into reading-order text (`raw_text`), ready to be handed
    to the text-cleaning module.

    Raises
    ------
    FileNotFoundError: if `image` is a path that does not exist.
    ValueError: if OCR could not be run on the given input (e.g. an empty
        or corrupt image).
    """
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
