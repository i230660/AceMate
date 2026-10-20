# FastAPI app entry point (run: uvicorn app.main:app --reload)

import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router

logger = logging.getLogger("app.startup")


# Load the models once at startup so the first request isn't slow
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Warm up the embedding and OCR models before serving requests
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

# Allow requests from any origin so the Expo app can reach the API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)
