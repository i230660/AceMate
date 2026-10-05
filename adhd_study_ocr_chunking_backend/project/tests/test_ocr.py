"""
The real PaddleOCR engine downloads multi-hundred-MB model weights on first
use, which isn't appropriate for a fast unit test suite (and won't work at
all in network-restricted CI). These tests instead mock `_get_engine()` so
`run_ocr()`'s own logic (region parsing, reading-order sorting, error
handling) is verified in isolation.

`test_ocr_smoke.py` (if present) can be used to run one real end-to-end
check against `sample_images/` when PaddleOCR is actually installed.
"""

from __future__ import annotations

import pytest

from app.ocr import ocr_service


class _FakeEngine:
    def __init__(self, result):
        self._result = result

    def predict(self, _image):
        return self._result


def _make_page(texts, scores, boxes=None):
    if boxes is None:
        boxes = [[[0, i * 20], [100, i * 20], [100, i * 20 + 15], [0, i * 20 + 15]] for i in range(len(texts))]
    return {"rec_texts": texts, "rec_scores": scores, "rec_polys": boxes}


def test_run_ocr_single_region(tmp_path, monkeypatch):
    fake_image = tmp_path / "sample.png"
    fake_image.write_bytes(b"fake-image-bytes")

    page = _make_page(["Photosynthesis"], [0.98])
    monkeypatch.setattr(ocr_service, "_get_engine", lambda: _FakeEngine([page]))

    result = ocr_service.run_ocr(str(fake_image))
    assert result.raw_text == "Photosynthesis"
    assert len(result.regions) == 1
    assert result.regions[0].confidence == pytest.approx(0.98)


def test_run_ocr_multiple_text_blocks_preserves_reading_order(tmp_path, monkeypatch):
    fake_image = tmp_path / "sample.png"
    fake_image.write_bytes(b"fake-image-bytes")

    # Deliberately out of order boxes: second line's box comes first in the
    # raw list, to verify _order_regions re-sorts top-to-bottom.
    texts = ["Second line", "First line", "Third line"]
    scores = [0.95, 0.97, 0.9]
    boxes = [
        [[0, 40], [100, 40], [100, 55], [0, 55]],   # y=40 -> should end up last
        [[0, 0], [100, 0], [100, 15], [0, 15]],     # y=0 -> should end up first
        [[0, 80], [100, 80], [100, 95], [0, 95]],   # y=80 -> should end up third
    ]
    page = _make_page(texts, scores, boxes)
    monkeypatch.setattr(ocr_service, "_get_engine", lambda: _FakeEngine([page]))

    result = ocr_service.run_ocr(str(fake_image))
    ordered_texts = [r.text for r in result.regions]
    assert ordered_texts == ["First line", "Second line", "Third line"]


def test_run_ocr_missing_file_raises():
    with pytest.raises(FileNotFoundError):
        ocr_service.run_ocr("/nonexistent/path/does_not_exist.png")


def test_run_ocr_empty_detection_returns_empty_text(tmp_path, monkeypatch):
    fake_image = tmp_path / "blank.png"
    fake_image.write_bytes(b"fake-image-bytes")

    page = _make_page([], [])
    monkeypatch.setattr(ocr_service, "_get_engine", lambda: _FakeEngine([page]))

    result = ocr_service.run_ocr(str(fake_image))
    assert result.raw_text == ""
    assert result.regions == []


def test_run_ocr_wraps_engine_errors(tmp_path, monkeypatch):
    fake_image = tmp_path / "corrupt.png"
    fake_image.write_bytes(b"not-a-real-image")

    class _BrokenEngine:
        def predict(self, _image):
            raise RuntimeError("decode failed")

    monkeypatch.setattr(ocr_service, "_get_engine", lambda: _BrokenEngine())

    with pytest.raises(ValueError):
        ocr_service.run_ocr(str(fake_image))
