# Modal deployment: the API on CPU and the fine-tuned model on a GPU (modal deploy modal_app.py)

import json
from pathlib import Path

import modal

app = modal.App("acemate-ocr-chunking")

ADAPTER_DIR = Path(__file__).parent / "models" / "refine_adapter"

image = (
    modal.Image.debian_slim(python_version="3.11")
    # System libraries needed by OpenCV and PaddlePaddle
    .apt_install("libgl1", "libglib2.0-0", "libgomp1")
    # CPU-only torch, so requirements.txt doesn't pull in CUDA
    .pip_install("torch", index_url="https://download.pytorch.org/whl/cpu")
    .pip_install_from_requirements("requirements.txt")
    .add_local_dir("app", "/root/app", copy=True, ignore=["**/__pycache__"])
    # Download the OCR and MiniLM weights into the image
    .run_commands(
        "cd /root && python -c 'from app.ocr.ocr_service import _get_engine; _get_engine()'",
        "python -c \"from sentence_transformers import SentenceTransformer; "
        "SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')\"",
    )
)
# Copy the adapter config so the web container knows a model exists
if (ADAPTER_DIR / "adapter_config.json").exists():
    image = image.add_local_file(
        str(ADAPTER_DIR / "adapter_config.json"), "/root/models/refine_adapter/adapter_config.json", copy=True
    )

# --- Refinement model (GPU, scale to zero) ------------------------------------------

# Max wait for the model before returning rule-only chunks. Long on purpose: the app should get
# the model's chunks; the rules are only a last resort if the GPU worker fails or hangs.
REFINE_TIMEOUT_S = 1200
# Max wait for the document-type call before the rules decide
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
        # Same path as locally, so this file finds the adapter in the GPU container
        .add_local_dir(str(ADAPTER_DIR), "/root/models/refine_adapter", copy=True)
    )

    # GPU worker for the fine-tuned model (ponytail: chunks run one by one; batch them if too slow)
    @app.cls(image=gpu_image, gpu="T4", max_containers=1, scaledown_window=120, timeout=1500)
    class Refiner:
        # Load the base model with the adapter once per container
        @modal.enter()
        def load(self):
            import torch
            from peft import AutoPeftModelForCausalLM
            from transformers import AutoTokenizer

            from app.chunking.refine import make_generate, make_generate_many

            model = AutoPeftModelForCausalLM.from_pretrained(
                "/root/models/refine_adapter", torch_dtype=torch.float16, device_map="cuda"
            )
            tokenizer = AutoTokenizer.from_pretrained("/root/models/refine_adapter")
            model = model.merge_and_unload().eval()
            self.generate_fn = make_generate(model, tokenizer)
            # every chunk answered together in GPU batches; only failed answers are re-asked one by one
            self.generate_many_fn = make_generate_many(model, tokenizer)

        # One raw model answer (used for the document-type call)
        @modal.method()
        def generate(self, prompt: str) -> str:
            return self.generate_fn(prompt)

        # Refine a list of chunks with the model
        @modal.method()
        def refine(self, chunks: list) -> list:
            from dataclasses import asdict

            from app.chunking.refine import refine_chunks
            from app.models.schemas import Chunk

            return [asdict(c) for c in refine_chunks(
                [Chunk(**c) for c in chunks], self.generate_fn, generate_many=self.generate_many_fn)]


# --- Web API --------------------------------------------------------------------------

# Web app; hooks in the GPU model when deployed (ponytail: one container to protect free credits)
@app.function(
    image=image,
    cpu=2,
    memory=4096,
    max_containers=1,
    scaledown_window=300,  # stay warm 5 min after the last request
    timeout=1800,
)
@modal.asgi_app()
def fastapi_app():
    from app.main import app as web_app

    if Refiner is not None:
        from dataclasses import asdict

        from app.api import routes
        from app.models.schemas import Chunk

        # Send chunks to the GPU worker and wait for the result
        def refine(chunks):
            call = Refiner().refine.spawn([asdict(c) for c in chunks])
            return [Chunk(**c) for c in call.get(timeout=REFINE_TIMEOUT_S)]

        # Ask the GPU worker for the document type and section roles
        def role_model(prompt):
            # A failure or timeout here falls back to the keyword rules.
            return Refiner().generate.spawn(prompt).get(timeout=ROLE_TIMEOUT_S)

        routes.REFINER = refine
        routes.ROLE_MODEL = role_model

    return web_app
