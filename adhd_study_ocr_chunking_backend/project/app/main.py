"""
FastAPI application entry point.

Run with:
    uvicorn app.main:app --reload
"""

import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router

logger = logging.getLogger("app.startup")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # The embedding model (and, on first use, PaddleOCR's detection/
    # recognition models) are loaded lazily and cached as singletons - see
    # app/chunking/embeddings.py and app/ocr/ocr_service.py. Without this
    # warmup, that load (plus a one-time model download the very first time)
    # happens inside whichever request is unlucky enough to be first,
    # making it look like /process-text or /process is just slow. Loading
    # them here means the cost is paid once at server startup instead.
    from app.chunking.embeddings import embed_sentences

    start = time.monotonic()
    embed_sentences(["Warming up the sentence embedding model."])
    logger.info("Embedding model warmed up in %.1fs", time.monotonic() - start)

    yield


app = FastAPI(
    title="ADHD Study Assistant - OCR & Chunking Service",
    description=(
        "OCR -> text cleaning -> semantic chunking pipeline for the "
        "ADHD-focused study assistant FYP. Converts a photo of study "
        "material into small, focused study chunks."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

# Wide-open CORS for local development so the React Native / Expo client
# (running from a phone, emulator, or Expo web preview) can reach this API
# regardless of which LAN address it's served from. Tighten this before any
# real deployment.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)
