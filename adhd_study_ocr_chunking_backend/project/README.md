---
title: ADHD Study OCR Chunking Backend
emoji: 📚
colorFrom: indigo
colorTo: purple
sdk: docker
app_port: 7860
pinned: false
---

# ADHD Study Assistant — OCR + Semantic Chunking Backend

A local, offline OCR → text-cleaning → semantic-chunking pipeline that turns a
photo of study material (a worksheet, textbook page, or handwritten notes)
into small, focused, ADHD-friendly study chunks.

This is **one component** of a larger Final Year Project (an ADHD-focused
study assistant). It does **not** include a frontend, a quiz generator, or
any ADHD-intervention logic — only the OCR → cleaning → chunking backend,
built so it can be connected to those pieces later.

```
Image
  │
  ▼
PaddleOCR (PP-OCRv5)              <- app/ocr/ocr_service.py
  │  detected text regions + confidence + reading order
  ▼
Text cleaning                     <- app/preprocessing/text_cleaner.py
  │  fixes line-wraps, hyphenation, whitespace — content untouched
  ▼
Sentence segmentation + heading detection   <- app/chunking/chunker.py
  │
  ▼
MiniLM sentence embeddings        <- app/chunking/embeddings.py
  │
  ▼
Adjacent cosine similarity → concept-boundary detection
  │
  ▼
Grouping into ADHD-friendly chunks (+ size limits)
  │
  ▼
Structured JSON response          <- app/api/routes.py (FastAPI)
```

---

## 1. What the system does

1. Accepts an uploaded image of study material.
2. Runs OCR (PaddleOCR, PP-OCRv5 models) to detect text regions and stitch
   them into reading-order text.
3. Cleans the raw OCR text (whitespace, broken line-wraps, hyphenation
   artifacts) without altering the actual wording.
4. Splits the text into sentences and detects probable headings.
5. Embeds each sentence with `sentence-transformers/all-MiniLM-L6-v2` and
   measures cosine similarity between adjacent sentences.
6. Groups sentences into small chunks along genuine concept boundaries
   (not fixed-length splitting), respecting soft size limits
   (~1–4 sentences, ~30–100 words) intended to be easy to read for someone
   who struggles with sustained attention.
7. Returns everything as structured JSON via a FastAPI endpoint.

Everything runs **locally** — no OpenAI/Claude/Gemini/paid APIs are used
anywhere in this pipeline.

---

## 2. Project structure

```
project/
├── app/
│   ├── main.py                  FastAPI app entry point
│   ├── api/
│   │   └── routes.py            /process and /health endpoints
│   ├── ocr/
│   │   └── ocr_service.py       PaddleOCR PP-OCRv5 wrapper
│   ├── chunking/
│   │   ├── chunker.py           sentence segmentation + semantic chunking
│   │   └── embeddings.py        MiniLM embedding wrapper
│   ├── preprocessing/
│   │   └── text_cleaner.py      OCR text cleanup
│   └── models/
│       └── schemas.py           shared dataclasses (TextRegion, Chunk, ...)
├── tests/
│   ├── test_preprocessing.py
│   ├── test_chunking.py
│   ├── test_ocr.py
│   └── test_api.py
├── sample_images/                drop your own test worksheets here
├── requirements.txt
├── pytest.ini
├── .gitignore
└── README.md
```

---

## 3. Installation

### Windows

```bat
:: 1. Create and activate a virtual environment (Python 3.11 recommended)
py -3.11 -m venv venv
venv\Scripts\activate

:: 2. Upgrade pip
python -m pip install --upgrade pip

:: 3. Install PaddlePaddle (CPU build) — do this BEFORE paddleocr
python -m pip install paddlepaddle==3.0.0

:: 4. Install the rest of the requirements (PaddleOCR, torch,
::    sentence-transformers, FastAPI, etc.)
python -m pip install -r requirements.txt
```

> If you have an NVIDIA GPU and want faster OCR/embeddings, install the GPU
> build of PaddlePaddle instead (see
> https://www.paddlepaddle.org.cn/en/install) and a CUDA build of PyTorch
> (see https://pytorch.org/get-started/locally/) before running step 4.

### macOS / Linux

```bash
python3.11 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install paddlepaddle==3.0.0
pip install -r requirements.txt
```

### First-run model downloads

The first time OCR or chunking actually runs, two sets of model weights are
downloaded automatically and cached locally:

- PaddleOCR's PP-OCRv5 detection + recognition models (via PaddleX's model
  hub, cached under `~/.paddlex` by default).
- `sentence-transformers/all-MiniLM-L6-v2` (~90 MB, cached under
  `~/.cache/huggingface` by default).

Both are one-time downloads; every run after that is fully offline. If your
machine has no internet access at all, pre-download these on another machine
and copy the cache directories over.

---

## 4. Running the FastAPI server

```bash
uvicorn app.main:app --reload
```

The API will be available at `http://127.0.0.1:8000`. Interactive docs
(Swagger UI) are auto-generated at `http://127.0.0.1:8000/docs`.

---

## 5. Testing

```bash
pytest
```

This runs 29 tests across preprocessing, chunking, OCR, and API layers.

**Design note:** the OCR and chunking tests mock the PaddleOCR engine and
the MiniLM embedding call respectively. This is intentional — it keeps the
test suite fast (< 1 second) and runnable offline / in CI without
downloading multi-hundred-MB model weights, while still fully exercising
the pipeline's own logic (region ordering, cleaning rules, boundary
detection, size limits, error handling). To sanity-check the real models
end-to-end, use the manual check in Section 8 once dependencies are
installed and the models have been downloaded once.

---

## 6. API usage

### `GET /health`

```json
{ "status": "ok" }
```

### `POST /process`

Multipart form upload, field name `file`. Accepts `.png .jpg .jpeg .bmp
.tiff .webp`.

```bash
curl -X POST "http://127.0.0.1:8000/process" \
  -F "file=@sample_images/worksheet.png"
```

**Example response** (truncated):

```json
{
  "ocr_text": "Photosynthesis is the process by which green plants\nconvert light energy into chemical energy...",
  "cleaned_text": "Photosynthesis is the process by which green plants convert light energy into chemical energy...",
  "regions": [
    { "text": "Photosynthesis is the process by which green plants", "confidence": 0.98, "box": [[42, 10], [420, 10], [420, 34], [42, 34]] }
  ],
  "source_text": "Photosynthesis is the process by which green plants convert light energy into chemical energy...",
  "chunks": [
    {
      "id": 1,
      "title": "Photosynthesis",
      "content": "Photosynthesis is the process by which green plants convert light energy into chemical energy.",
      "word_count": 15,
      "source_sentences": [0]
    },
    {
      "id": 2,
      "title": "Chlorophyll absorbs sunlight",
      "content": "Chlorophyll absorbs sunlight and provides the energy required for the reaction.",
      "word_count": 11,
      "source_sentences": [1]
    }
  ]
}
```

---

## 7. Example input → output (chunking only)

**Input (cleaned text):**

> "Photosynthesis is the process by which green plants convert light energy
> into chemical energy. Chlorophyll absorbs sunlight and provides the energy
> required for the reaction. Plants take in carbon dioxide from the
> atmosphere and water through their roots. These substances are converted
> into glucose and oxygen."

**Output chunks:**

1. "Photosynthesis is the process by which green plants convert light
   energy into chemical energy."
2. "Chlorophyll absorbs sunlight and provides the energy required for the
   reaction."
3. "Plants take in carbon dioxide from the atmosphere and water through
   their roots."
4. "These substances are converted into glucose and oxygen."

If two adjacent sentences are strongly related (high cosine similarity),
they are kept in the same chunk instead of being split apart.

---

## 8. Manual end-to-end check (once dependencies are installed)

```python
from app.ocr.ocr_service import run_ocr
from app.preprocessing.text_cleaner import clean_text
from app.chunking.chunker import generate_chunks

ocr_result = run_ocr("sample_images/your_worksheet.png")
cleaned = clean_text(ocr_result.raw_text)
result = generate_chunks(cleaned)

import json
print(json.dumps(result.to_dict(), indent=2))
```

Put a real photo of a worksheet/textbook page in `sample_images/` first —
this repo does not ship one.

---

## 9. Why PP-OCRv5?

PP-OCRv5 is PaddleOCR's latest-generation detection + recognition model
family. Compared to earlier PP-OCR generations it offers meaningfully
better accuracy on real-world photographed documents (as opposed to clean
scans) — which matters here because the actual input is a phone photo of a
worksheet, often with uneven lighting, slight rotation, or shadows. It also
ships mobile-sized model variants that keep inference fast on CPU, which
keeps this component usable without requiring a GPU.

## 10. Why all-MiniLM-L6-v2?

`all-MiniLM-L6-v2` is a small (~80 MB, 6-layer) sentence embedding model
that produces 384-dimensional embeddings. It's specifically distilled for
sentence-level semantic similarity tasks, runs fast on CPU (important since
this pipeline should stay usable without a GPU), and is a de-facto standard
"good default" embedding model in the sentence-transformers ecosystem — a
good fit for the relatively short, factual sentences found in study
material, without the latency/size cost of a larger embedding model.

## 11. How the semantic chunking algorithm works

1. **Sentence segmentation.** Cleaned text is split line by line; a line
   that looks like a heading (short, no ending punctuation, ALL CAPS or
   Title Case — see `is_probable_heading` in `text_cleaner.py`) is flagged
   separately rather than parsed as a sentence. Remaining lines are split
   into sentences using punctuation cues, with a small hard-coded
   abbreviation list (`e.g.`, `i.e.`, `Dr.`, ...) to avoid false splits.
2. **Embedding.** Every content sentence is embedded with MiniLM
   (normalized, so cosine similarity is a simple dot product).
3. **Boundary detection.** For each pair of adjacent sentences, cosine
   similarity is compared against a similarity threshold (default `0.55`)
   and against the document's own running-average similarity (to catch a
   sharp *relative* drop even when the document is generally more or less
   "similar" throughout). A sentence pair below either signal is marked as
   a concept boundary.
4. **Grouping.** Sentences are grouped sequentially, starting a new chunk
   at each detected boundary, and also forcing a new chunk if the current
   one would exceed the soft size limits (default: 4 sentences / 100
   words) — this guarantees no runaway chunk even in a low-boundary
   document, and directly implements the ADHD-friendly sizing goal (PART
   5).
5. **Titling.** If a heading immediately precedes a chunk's first sentence,
   the heading becomes the chunk's title. Otherwise, the title is derived
   from the chunk's own first sentence — either the words before its first
   linking verb ("Photosynthesis **is** the process..." → "Photosynthesis"),
   or, failing that, its first few words. No LLM is used for titling.

The two similarity thresholds (`similarity_threshold`, `relative_drop`) and
the two size limits (`max_sentences`, `max_words`) are all keyword arguments
on `generate_chunks(...)`, so they can be tuned per subject/reading level
without touching the algorithm itself.

---

## 12. Deploying to Hugging Face Spaces

The repo ships a `Dockerfile` targeting the Spaces **Docker SDK**. The YAML
block at the top of this README is the Space config card — Spaces reads it,
GitHub ignores it.

```bash
# 1. Create the Space (SDK: Docker) at https://huggingface.co/new-space
# 2. Push this project/ directory to it
git init
git remote add space https://huggingface.co/spaces/<user>/<space-name>
git add . && git commit -m "Deploy OCR + chunking backend"
git push space main
```

The first build takes ~15–20 minutes: it installs paddlepaddle + a CPU-only
torch and bakes the PP-OCRv5 and MiniLM weights into the image so the first
real request isn't stuck downloading them.

Once it's running:

```bash
curl https://<user>-<space-name>.hf.space/health
curl -X POST https://<user>-<space-name>.hf.space/process -F "file=@worksheet.png"
```

Point the mobile app at it with an env var (no code change):

```bash
EXPO_PUBLIC_API_URL=https://<user>-<space-name>.hf.space npx expo start
```

**Things to know about the free CPU tier:** 2 vCPU / 16 GB RAM, so OCR on a
phone photo takes a few seconds per request. The Space sleeps after 48h of
inactivity and needs ~1 minute to wake. Disk is ephemeral — nothing this API
writes (temp uploads) is meant to survive a restart anyway. CORS is already
wide open (`app/main.py`), which is what makes the Expo client work against
the Space; restrict `allow_origins` if this ever holds real user data.

---

## 13. Connecting this to a frontend later

- The FastAPI `/process` endpoint is the integration point: send it an
  image, get back `ocr_text`, `cleaned_text`, `regions` (with bounding
  boxes, useful if a frontend wants to highlight text on the original
  image), and `chunks` (ready to render as study cards).
- Each chunk carries `source_sentences`, the indices of the sentences it
  was built from, so a frontend/quiz module can later trace a chunk back to
  its position in the original text.
- The three layers (`ocr`, `preprocessing`, `chunking`) are independent
  Python modules with plain-dataclass interfaces (`app/models/schemas.py`),
  so any of them can be swapped, reused standalone, or wrapped by a
  different API framework without touching the others.
