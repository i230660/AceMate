# Hugging Face Space (Docker SDK). Serves the FastAPI app on port 7860.
FROM python:3.11-slim

# libgl1 + libglib2.0-0 are needed by opencv (pulled in by paddleocr);
# libgomp1 is needed by paddlepaddle.
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgl1 libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Spaces run the container as uid 1000, so everything written at runtime
# (model caches, temp uploads) has to be owned by that user.
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    HF_HOME=/home/user/.cache/huggingface \
    PYTHONUNBUFFERED=1

WORKDIR $HOME/app

COPY --chown=user requirements.txt .
# CPU-only torch first, so the plain `torch>=2.2` line in requirements.txt
# doesn't drag in the CUDA wheels (~2.5 GB) that a CPU Space can't use.
RUN pip install --no-cache-dir --user --index-url https://download.pytorch.org/whl/cpu torch \
 && pip install --no-cache-dir --user -r requirements.txt

COPY --chown=user app ./app

# Bake the PP-OCRv5 and MiniLM weights into the image. Otherwise a cold Space
# downloads several hundred MB inside whichever request arrives first.
RUN python -c "from app.ocr.ocr_service import _get_engine; _get_engine()" \
 && python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')"

EXPOSE 7860
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "7860"]
