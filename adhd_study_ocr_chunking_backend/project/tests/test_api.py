from __future__ import annotations

import io

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.api import routes
from app.chunking import chunker
from app.main import app
from app.models.schemas import OCRResult, TextRegion

client = TestClient(app)


def _fake_embed(sentences):
    # Simple deterministic stand-in so /process doesn't need to download
    # the real MiniLM model during tests.
    vectors = np.zeros((len(sentences), 8), dtype=np.float32)
    for i in range(len(sentences)):
        vectors[i, i % 8] = 1.0
    return vectors


@pytest.fixture(autouse=True)
def _patch_embeddings(monkeypatch):
    monkeypatch.setattr(chunker, "embed_sentences", _fake_embed)


def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_process_endpoint_returns_ocr_text_cleaned_text_and_chunks(monkeypatch):
    fake_result = OCRResult(
        regions=[TextRegion(text="Photosynthesis is the process of making food.", confidence=0.95)],
        raw_text="Photosynthesis is the process of making food.",
    )
    monkeypatch.setattr(routes, "run_ocr", lambda _path: fake_result)

    fake_file = io.BytesIO(b"fake-image-bytes")
    response = client.post(
        "/process",
        files={"file": ("worksheet.png", fake_file, "image/png")},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["ocr_text"] == fake_result.raw_text
    assert "cleaned_text" in data
    assert "chunks" in data
    assert len(data["chunks"]) >= 1
    assert data["chunks"][0]["content"]


def test_process_endpoint_rejects_unsupported_file_type():
    fake_file = io.BytesIO(b"not an image")
    response = client.post(
        "/process",
        files={"file": ("notes.txt", fake_file, "text/plain")},
    )
    assert response.status_code == 400


def test_process_endpoint_returns_422_when_no_text_detected(monkeypatch):
    fake_result = OCRResult(regions=[], raw_text="")
    monkeypatch.setattr(routes, "run_ocr", lambda _path: fake_result)

    fake_file = io.BytesIO(b"fake-image-bytes")
    response = client.post(
        "/process",
        files={"file": ("blank.png", fake_file, "image/png")},
    )
    assert response.status_code == 422
