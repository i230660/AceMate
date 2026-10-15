"""
Modal deployment of the FastAPI app (same image recipe as the Dockerfile),
plus the fine-tuned refinement model on a scale-to-zero GPU.

Deploy from this directory with:
    pip install modal
    modal setup
    modal deploy modal_app.py

`modal deploy` prints the public https URL; use it as EXPO_PUBLIC_API_URL.

The model part is only deployed when a trained adapter is present in
models/refine_adapter/ (from the training notebook). Without one, the API
serves the rule-based chunks alone.
"""

import json
from pathlib import Path

import modal

app = modal.App("acemate-ocr-chunking")

ADAPTER_DIR = Path(__file__).parent / "models" / "refine_adapter"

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
# This file is re-run inside the web container to find the functions, and
# there `models/` only exists if it is copied in. Without the adapter's config
# the web app would decide there is no model and never call it.
if (ADAPTER_DIR / "adapter_config.json").exists():
    image = image.add_local_file(
        str(ADAPTER_DIR / "adapter_config.json"), "/root/models/refine_adapter/adapter_config.json", copy=True
    )

# --- Refinement model (GPU, scale to zero) ------------------------------------------

# How long a request waits for the model before answering with the rule-based
# chunks. A cold GPU start can take longer than this; the model keeps loading
# in the background, so the next request finds it warm.
# Every chunk now gets a summary, so a long brief takes a few minutes.
REFINE_TIMEOUT_S = 300
# The role call comes first and is one short answer; if the GPU is still
# waking up, the rules classify the document instead.
ROLE_TIMEOUT_S = 45

Refiner = None
if (ADAPTER_DIR / "adapter_config.json").exists():
    # The adapter records which base model it was trained on.
    BASE_MODEL = json.loads((ADAPTER_DIR / "adapter_config.json").read_text())["base_model_name_or_path"]

    gpu_image = (
        modal.Image.debian_slim(python_version="3.11")
        .pip_install("torch", "transformers>=4.45", "peft>=0.13", "accelerate", "numpy")
        # Bake the base weights in, as with the OCR models above.
        .run_commands(
            f"python -c \"from huggingface_hub import snapshot_download; snapshot_download('{BASE_MODEL}')\""
        )
        .add_local_dir("app", "/root/app", copy=True, ignore=["**/__pycache__"])
        # Same path as on disk: this file is re-run in the GPU container too, and
        # must find the adapter there to define the class.
        .add_local_dir(str(ADAPTER_DIR), "/root/models/refine_adapter", copy=True)
    )

    # ponytail: one GPU container and greedy decoding, chunk by chunk, so a
    # long worksheet takes about a minute; batch the first pass of prompts if
    # that is too slow for the app.
    @app.cls(image=gpu_image, gpu="T4", max_containers=1, scaledown_window=120, timeout=600)
    class Refiner:
        @modal.enter()
        def load(self):
            import torch
            from peft import AutoPeftModelForCausalLM
            from transformers import AutoTokenizer

            from app.chunking.refine import make_generate

            model = AutoPeftModelForCausalLM.from_pretrained(
                "/root/models/refine_adapter", torch_dtype=torch.float16, device_map="cuda"
            )
            tokenizer = AutoTokenizer.from_pretrained("/root/models/refine_adapter")
            self.generate_fn = make_generate(model.merge_and_unload().eval(), tokenizer)

        @modal.method()
        def generate(self, prompt: str) -> str:
            """One raw model answer (the document-type and section-role call)."""
            return self.generate_fn(prompt)

        @modal.method()
        def refine(self, chunks: list) -> list:
            from dataclasses import asdict

            from app.chunking.refine import refine_chunks
            from app.models.schemas import Chunk

            return [asdict(c) for c in refine_chunks([Chunk(**c) for c in chunks], self.generate_fn)]


# --- Web API --------------------------------------------------------------------------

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

    if Refiner is not None:
        from dataclasses import asdict

        from app.api import routes
        from app.models.schemas import Chunk

        def refine(chunks):
            call = Refiner().refine.spawn([asdict(c) for c in chunks])
            return [Chunk(**c) for c in call.get(timeout=REFINE_TIMEOUT_S)]

        def role_model(prompt):
            # A failure or timeout here falls back to the keyword rules.
            return Refiner().generate.spawn(prompt).get(timeout=ROLE_TIMEOUT_S)

        routes.REFINER = refine
        routes.ROLE_MODEL = role_model

    return web_app
