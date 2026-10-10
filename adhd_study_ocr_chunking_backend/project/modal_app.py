"""
Modal deployment of the FastAPI app (same image recipe as the Dockerfile).

Deploy from this directory with:
    pip install modal
    modal setup
    modal deploy modal_app.py

`modal deploy` prints the public https URL; use it as EXPO_PUBLIC_API_URL.
"""

import modal

app = modal.App("acemate-ocr-chunking")

image = (
    modal.Image.debian_slim(python_version="3.11")
    # libgl1 + libglib2.0-0 are needed by opencv (pulled in by paddleocr);
    # libgomp1 is needed by paddlepaddle.
    .apt_install("libgl1", "libglib2.0-0", "libgomp1")
    # CPU-only torch first, so the plain `torch>=2.2` line in requirements.txt
    # doesn't drag in the CUDA wheels.
    .pip_install("torch", index_url="https://download.pytorch.org/whl/cpu")
    .pip_install_from_requirements("requirements.txt")
    .add_local_dir("app", "/root/app", copy=True, ignore=["**/__pycache__"])
    # Bake the PP-OCRv5 and MiniLM weights into the image. Otherwise every
    # cold start downloads several hundred MB before the first request.
    .run_commands(
        "cd /root && python -c 'from app.ocr.ocr_service import _get_engine; _get_engine()'",
        "python -c \"from sentence_transformers import SentenceTransformer; "
        "SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')\"",
    )
)


# ponytail: one container, one request at a time, so free credits can't be
# burned by a burst; raise max_containers if requests start queueing.
@app.function(
    image=image,
    cpu=2,
    memory=4096,
    max_containers=1,
    scaledown_window=300,  # stay warm 5 min after the last request
    timeout=600,
)
@modal.asgi_app()
def fastapi_app():
    from app.main import app as web_app

    return web_app
