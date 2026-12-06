# API routes: text or image in, cleaned text and study chunks out

from __future__ import annotations

import logging
import shutil
import tempfile
from pathlib import Path
from typing import Callable, List, Optional

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel

from app.chunking.chunker import generate_chunks
from app.models.schemas import Chunk, ChunkingResult
from app.ocr.ocr_service import run_ocr
from app.ocr.pdf_service import run_pdf
from app.preprocessing.text_cleaner import clean_text

router = APIRouter()
logger = logging.getLogger("app.api")

# Set by modal_app.py when the model is deployed: refines rule-made chunks
REFINER: Optional[Callable[[List[Chunk]], List[Chunk]]] = None
# Set by modal_app.py too: classifies the document and its sections
ROLE_MODEL: Optional[Callable[[str], str]] = None


# Chunk the text with the rules, then refine with the model if one is set
def _chunk(cleaned: str) -> ChunkingResult:
    result = generate_chunks(cleaned, role_model=ROLE_MODEL)
    if REFINER is None or not result.chunks:
        return result
    try:
        return ChunkingResult(source_text=result.source_text, chunks=REFINER(result.chunks), doc_type=result.doc_type)
    except Exception:  # the model is an extra; the rule chunks always stand
        logger.exception("Refinement failed; returning the rule-based chunks")
        return result

_ALLOWED_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".webp", ".pdf"}


# Response body of /health
class HealthResponse(BaseModel):
    status: str


# Request body of /process-text
class TextPayload(BaseModel):
    text: str


# Liveness check
@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok")


# Chunk pasted text
# plain def (not async): FastAPI runs these in a thread, so a long request doesn't freeze the server
@router.post("/process-text")
def process_text(payload: TextPayload):
    if not payload.text or not payload.text.strip():
        raise HTTPException(status_code=422, detail="No text was provided.")

    cleaned = clean_text(payload.text)
    chunking_result = _chunk(cleaned)

    return {
        "ocr_text": payload.text,
        "cleaned_text": cleaned,
        "regions": [],
        **chunking_result.to_dict(),
    }


# OCR an uploaded image or read a PDF, then chunk its text
@router.post("/process")
def process_image(file: UploadFile = File(...)):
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
        ocr_result = run_pdf(tmp_path) if suffix == ".pdf" else run_ocr(tmp_path)
        if not ocr_result.raw_text.strip():
            raise HTTPException(
                status_code=422,
                detail=f"No text could be detected in the uploaded {'PDF' if suffix == '.pdf' else 'image'}.",
            )

        cleaned = clean_text(ocr_result.raw_text)
        chunking_result = _chunk(cleaned)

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
