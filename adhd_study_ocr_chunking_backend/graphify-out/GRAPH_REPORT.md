# Graph Report - adhd_study_ocr_chunking_backend  (2026-09-07)

## Corpus Check
- Corpus is ~34,051 words - fits in a single context window. You may not need a graph.

## Summary
- 419 nodes · 741 edges · 23 communities (13 shown, 6 thin omitted)
- Extraction: 98% EXTRACTED · 2% INFERRED · 0% AMBIGUOUS · INFERRED: 12 edges (avg confidence: 0.79)
- Token cost: 273,383 input · 0 output

## Community Hubs (Navigation)
- Mobile App UI & Navigation
- Sentence Structure Classification
- OCR Service & API Tests
- Chunk Generation & Titling Tests
- Text Preprocessing & Segmentation
- Project Docs & Dependencies
- Semantic Chunking Engine
- Mobile App Config (app.json)
- Mobile Upload & Processing Screen
- Mobile Dependencies (package.json)
- FastAPI Routes & Entrypoint
- Mobile Dev Scripts & Tooling
- Mobile TypeScript Config
- Android Icon Background Asset
- Android Icon Foreground Asset
- Android Icon Monochrome Asset
- Favicon Asset
- App Icon Asset
- Splash Icon Asset

## God Nodes (most connected - your core abstractions)
1. `generate_chunks()` - 35 edges
2. `clean_text()` - 22 edges
3. `run_ocr()` - 14 edges
4. `BreakItDownScreen()` - 14 edges
5. `classify_chunk_type()` - 13 edges
6. `is_task_sentence()` - 12 edges
7. `requirements.txt (Python dependency manifest)` - 12 edges
8. `segment_sentences()` - 11 edges
9. `expo` - 11 edges
10. `react` - 11 edges

## Surprising Connections (you probably didn't know these)
- `ADHD Study OCR Chunking Backend (README)` --semantically_similar_to--> `Photosynthesis Sample Study Text`  [INFERRED] [semantically similar]
  project/README.md → project/sample_texts/photosynthesis.txt
- `Photosynthesis Sample Study Text` --semantically_similar_to--> `Water Cycle Sample Study Text`  [INFERRED] [semantically similar]
  project/sample_texts/photosynthesis.txt → project/sample_texts/water_cycle.txt
- `process_text()` --calls--> `generate_chunks()`  [EXTRACTED]
  project/app/api/routes.py → project/app/chunking/chunker.py
- `process_text()` --calls--> `clean_text()`  [EXTRACTED]
  project/app/api/routes.py → project/app/preprocessing/text_cleaner.py
- `process_image()` --calls--> `generate_chunks()`  [EXTRACTED]
  project/app/api/routes.py → project/app/chunking/chunker.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Mobile Expo Client Documentation** — project_mobile_agents, project_mobile_claude, project_readme_mobile_expo_app [INFERRED 0.75]
- **PaddleOCR PP-OCRv5 Dependency Stack** — project_requirements_paddlepaddle, project_requirements_paddleocr, project_readme_paddleocr_pp_ocrv5 [INFERRED 0.85]
- **Sample Study Passages for ADHD Chunking Pipeline** — project_sample_texts_photosynthesis, project_sample_texts_water_cycle, project_readme_semantic_chunking_algorithm [INFERRED 0.70]

## Communities (23 total, 6 thin omitted)

### Community 0 - "Mobile App UI & Navigation"
Cohesion: 0.05
Nodes (64): App(), main, name, private, version, Props, SegmentedControl(), SegmentOption (+56 more)

### Community 1 - "Sentence Structure Classification"
Cohesion: 0.08
Nodes (48): classify_chunk_type(), content_words(), continues_previous_topic(), detect_task_flags(), is_question(), is_task_continuation(), is_task_sentence(), naming_phrase() (+40 more)

### Community 2 - "OCR Service & API Tests"
Cohesion: 0.07
Nodes (29): ImageInput, OCRResult, A single detected text region coming out of OCR. `box` is the quadrilateral…, Smallest y-coordinate of the box, used for reading-order sorting., Smallest x-coordinate of the box, used for reading-order sorting., Full result of running OCR on one image., TextRegion, _get_engine() (+21 more)

### Community 3 - "Chunk Generation & Titling Tests"
Cohesion: 0.09
Nodes (37): generate_chunks(), generate_title(), Produce a short chunk title without using an LLM: 1. Prefer the term the…, Title a task by the concept it belongs to ("Practice: Evaporation"), so the…, Full semantic chunking pipeline entry point. Parameters ----------…, _task_title(), _fake_embed(), _patch_embeddings() (+29 more)

### Community 4 - "Text Preprocessing & Segmentation"
Cohesion: 0.09
Nodes (34): Split a single line of text into sentences using punctuation cues., Turn cleaned text into an ordered list of Sentence objects. Each sentence…, segment_sentences(), _split_line_into_sentences(), clean_text(), is_probable_heading(), _normalize_whitespace(), Text cleaning for raw OCR output. The goal here is narrow on purpose: fix the… (+26 more)

### Community 5 - "Project Docs & Dependencies"
Cohesion: 0.08
Nodes (35): Mobile AGENTS.md (Expo Version Warning), Expo SDK v57 Versioned Docs, Mobile CLAUDE.md, ADHD Study OCR Chunking Backend (README), ADHD-Friendly Chunk Sizing (soft size limits), FastAPI Web Framework (serving layer), Hugging Face Spaces Docker Deployment, all-MiniLM-L6-v2 (sentence embedding model choice) (+27 more)

### Community 6 - "Semantic Chunking Engine"
Cohesion: 0.09
Nodes (25): find_semantic_boundaries(), group_sentences(), _is_concept_boundary(), ndarray, Semantic chunking of cleaned OCR text into small, focused, ADHD-friendly study…, Purely similarity-based boundary detection (kept as a standalone, reusable…, Decide whether two adjacent *explanatory* sentences belong to different…, Group content-sentence indices into chunks. Structural rules come first: - an… (+17 more)

### Community 7 - "Mobile App Config (app.json)"
Cohesion: 0.08
Nodes (23): backgroundColor, backgroundImage, foregroundImage, monochromeImage, adaptiveIcon, permissions, predictiveBackGestureEnabled, expo (+15 more)

### Community 8 - "Mobile Upload & Processing Screen"
Cohesion: 0.16
Nodes (17): handleResponse(), processImage(), processText(), API_BASE_URL, BreakItDownScreen(), addItem(), handlePdfUpload(), handlePhotoUpload() (+9 more)

### Community 9 - "Mobile Dependencies (package.json)"
Cohesion: 0.12
Nodes (17): dependencies, expo, expo-constants, expo-document-picker, expo-file-system, expo-image-picker, expo-linear-gradient, expo-status-bar (+9 more)

### Community 10 - "FastAPI Routes & Entrypoint"
Cohesion: 0.19
Nodes (13): BaseModel, FastAPI, get, post, health(), HealthResponse, process_image(), process_text() (+5 more)

### Community 11 - "Mobile Dev Scripts & Tooling"
Cohesion: 0.21
Nodes (8): devDependencies, @types/react, typescript, scripts, android, ios, start, web

### Community 12 - "Mobile TypeScript Config"
Cohesion: 0.40
Nodes (4): compilerOptions, strict, extends, expo/tsconfig.base

## Knowledge Gaps
- **89 isolated node(s):** `name`, `slug`, `version`, `orientation`, `icon` (+84 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 173 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **6 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `generate_chunks()` connect `Chunk Generation & Titling Tests` to `Sentence Structure Classification`, `FastAPI Routes & Entrypoint`, `Text Preprocessing & Segmentation`, `Semantic Chunking Engine`?**
  _High betweenness centrality (0.058) - this node is a cross-community bridge._
- **Why does `run_ocr()` connect `OCR Service & API Tests` to `FastAPI Routes & Entrypoint`?**
  _High betweenness centrality (0.028) - this node is a cross-community bridge._
- **Why does `clean_text()` connect `Text Preprocessing & Segmentation` to `FastAPI Routes & Entrypoint`?**
  _High betweenness centrality (0.026) - this node is a cross-community bridge._
- **What connects `name`, `slug`, `version` to the rest of the system?**
  _89 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Mobile App UI & Navigation` be split into smaller, more focused modules?**
  _Cohesion score 0.05350140056022409 - nodes in this community are weakly interconnected._
- **Should `Sentence Structure Classification` be split into smaller, more focused modules?**
  _Cohesion score 0.07510204081632653 - nodes in this community are weakly interconnected._
- **Should `OCR Service & API Tests` be split into smaller, more focused modules?**
  _Cohesion score 0.07317073170731707 - nodes in this community are weakly interconnected._