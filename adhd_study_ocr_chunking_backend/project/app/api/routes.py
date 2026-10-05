"""
FastAPI routes exposing the OCR -> cleaning -> chunking pipeline.

Endpoints
---------
POST /process  - upload an image, get OCR text, cleaned text, and chunks.
GET  /health   - simple liveness check.
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel

from app.chunking.chunker import generate_chunks
from app.ocr.ocr_service import run_ocr
from app.preprocessing.text_cleaner import clean_text

router = APIRouter()

_ALLOWED_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".webp"}


class HealthResponse(BaseModel):
    status: str


class TextPayload(BaseModel):
    text: str


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.post("/process-text")
async def process_text(payload: TextPayload):
    if not payload.text or not payload.text.strip():
        raise HTTPException(status_code=422, detail="No text was provided.")

    cleaned = clean_text(payload.text)
    chunking_result = generate_chunks(cleaned)

    return {
        "ocr_text": payload.text,
        "cleaned_text": cleaned,
        "regions": [],
        **chunking_result.to_dict(),
    }


@router.post("/process")
async def process_image(file: UploadFile = File(...)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in _ALLOWED_SUFFIXES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{suffix}'. Allowed: {sorted(_ALLOWED_SUFFIXES)}",
        )

    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        shutil.copyfileobj(file.file, tmp)
        tmp_path = tmp.name

    try:
        ocr_result = run_ocr(tmp_path)
        if not ocr_result.raw_text.strip():
            raise HTTPException(
                status_code=422,
                detail="No text could be detected in the uploaded image.",
            )

        cleaned = clean_text(ocr_result.raw_text)
        chunking_result = generate_chunks(cleaned)

        return {
            "ocr_text": ocr_result.raw_text,
            "cleaned_text": cleaned,
            "regions": [
                {
                    "text": r.text,
                    "confidence": r.confidence,
                    "box": r.box,
                }
                for r in ocr_result.regions
            ],
            **chunking_result.to_dict(),
        }
    except HTTPException:
        raise
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        Path(tmp_path).unlink(missing_ok=True)
