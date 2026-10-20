# data_gen: offline dataset generation

**Offline, not part of the shipped system.** Nothing in this folder is copied
into the Docker image or the Modal app (`data_gen/` is in `.dockerignore`, and
`modal_app.py` only copies `app/`). The scripts here only read and write local
files. They never call a model API. The two steps that need a "teacher" LLM are
run by you, with any LLM you choose, hosted or local; only the saved answers
enter the repository, as static files.

## What the dataset is for

The shipped pipeline is rules, then one narrow model call per chunk
(`app/chunking/refine.py`). The dataset trains and evaluates that call only:

- **input**: one rule-made chunk, shown as numbered units, plus its shared
  instruction (exactly the text `refine.build_prompt` produces)
- **output**: `{"title", "summary", "done_when", "needs_split", "split_points"}`

The teacher never chunks a worksheet. The shipped rule chunker does that, here
as in production, so training inputs look like production inputs.

## Steps

Run everything from the project directory.

| # | Who | Command or action | Result |
|---|---|---|---|
| 1 | script | `python -m data_gen.pipeline plan` | `work/plan.jsonl`, one prompt per document in `work/prompts/worksheets/` (worksheets and briefs) |
| 2 | **you** | Run each document prompt through your LLM | Save each answer as `work/raw/worksheets/<same name>.txt` |
| 3 | script | `python -m data_gen.pipeline noise` | Noisy copies (`w0012n.txt`) of about 30% of the documents |
| 4 | script | `python -m data_gen.pipeline role-prompts` | One role prompt per document in `work/prompts/roles/`: worksheet or brief, and a role for each section |
| 5 | **you** | Run each role prompt through your LLM | Save each answer as `work/raw/roles/<id>.json` |
| 6 | script | `python -m data_gen.pipeline label-prompts` | One chunk-labelling prompt per document in `work/prompts/labels/`, cut using the role labels from step 5 |
| 7 | **you** | Run each label prompt through your LLM | Save each answer as `work/raw/labels/<id>.json` |
| 8 | script | `python -m data_gen.pipeline assemble` | `dataset/train.jsonl`, `val.jsonl`, `test.jsonl` (rows of both tasks, `"task": "roles"` or `"refine"`), `rejected.jsonl`, `report.json`, `review_sample.md`, `gold/<id>.json` |
| 9 | **you** | Review `dataset/review_sample.md` against the checklist below | Fix or drop what fails, then rerun step 8 |

Steps 5 must come before 6: a brief is cut into chunks according to its section
roles, so the chunk labels have to be made on the same cut the system will make.

Steps 6 and 8 run the real chunker, which loads the MiniLM embedding model, so
they need the backend's Python environment. Add `--stub-embeddings` before the
command name for a quick dry run without the model; do not build the final
dataset that way, because chunk boundaries can differ.

The teacher is swappable at steps 2 and 5: the prompt files are plain text and
do not depend on any provider.

## Shorter route: directly written examples

Instead of whole worksheets, an LLM can write single steps with their labels,
one JSON object per line.

| # | Who | Command or action | Result |
|---|---|---|---|
| 1 | script | `python -m data_gen.pipeline example-prompts` | One prompt per subject in `work/prompts/examples/` (the file name says which split that subject lands in) |
| 2 | **you** | Run each prompt through your LLM | Save each answer as a `.jsonl` file in `work/raw/examples/` |
| 3 | script | `python -m data_gen.pipeline assemble` | Same outputs as the worksheet route; both routes are merged if both exist |

`assemble` holds these examples to the same bar, plus two checks of their own:

- `rules_would_split`: the body is run through the rule chunker and must come
  out as one chunk. A body the rules would cut up never reaches the model in
  the real system, so it is not training data for it.
- `split_not_on_unit_boundary`: a split is given as `split_before`, the first
  words of each new part, and each must match the start of exactly one unit.
  (Unit numbers in `split_points` are still accepted, but an LLM writing
  free-hand cannot see the units, so its numbers are often wrong.)

Curly quotes from a chat window are repaired on reading. Examples are split by
subject only, so use the subject text the prompt gives.

This route is quicker but weaker than the worksheet route: the bodies are what
an LLM imagines a chunk looks like, not what the rules actually produce from a
real page (shared instructions, table rows, noise). Use it to add volume, not
as the only source, and keep the test set from the worksheet route.

## What is varied

**Document types.** About a third of the plan is assignment briefs, in six
deliberately different layouts (metadata block with an addendum, deadline in
prose with a marking-scheme table, numbered tasks with a criteria list, a lab
report brief with a prose rubric, an essay with a levels rubric, and plain
paragraphs with no headings). The section-role model has to learn to judge a
section by what it says, so no single course's headings may dominate. The lab
report layout is held out for test and the essay layout for validation.

Set in `pipeline.py`; `plan` cycles through every subject and layout pair.

- **Subjects (14):** HCI, databases, operating systems, calculus, essay
  writing, chemistry lab reports, statistics, biology, physics, Python
  programming, geography, economics, history source analysis, psychology.
- **Layouts (10):** sections with tables; instruction block then table;
  instruction row inside a table; numbered `1.`; numbered `1)` with `(a)`
  sub-parts; `Q1` style; free-text prompts and sentence starters; reading
  passage then questions; one scenario with lettered parts; bulleted checklist.
- **Task types (7):** choose and justify, rewrite, diagnose and mitigate, write
  a paragraph, reading only, calculate, short answer.
- **Hard cases, oversampled (60% of worksheets carry one or two):** two
  deliverables in one sentence; instruction separated from its table; very
  short tasks; one very long task; choose-and-justify that looks like two
  outputs but is one; stated section times.
- **Also varied:** numbering style, number of sections, level, and blank sheet
  versus answer key (15% arrive with answers filled in).

## Noise

`noise.py` makes a noisy copy of a worksheet with one to three of: OCR
character errors, stray page numbers, merged table cells, inconsistent
bullets, hard-wrapped lines, missing headers. It is seeded, so the same seed
gives the same copy. A noisy copy is labelled like any other worksheet and
always stays in the same split as its source.

## Filtering

`assemble` applies each teacher label through the shipped refinement code, then
runs the Phase 2 validator on the resulting chunks. An example enters the
dataset only if the label parses strictly and every chunk it produces passes.
Everything else goes to `rejected.jsonl` with its reason codes; `report.json`
counts them. A worksheet whose label count does not match its chunk count is
skipped whole and counted in the report.

## Splits

Splits are by subject and by layout, never by random row:

- **test:** subjects economics and history source analysis, and the lettered
  parts layout in any subject
- **validation:** subject psychology, and the bulleted checklist layout
- **train:** everything else

So no test or validation example shares a subject or a layout with training.
`assemble` asserts this before writing.

## Seed set

`seeds.jsonl` holds 14 hand-written examples covering every task type, three
of them splits and two of them tempting non-splits. They are used as the
few-shot examples in the label prompts and will be the few-shot examples for
the Phase 5 baseline. `check_seeds` verifies them against the parser and title
rules every time `label-prompts` or `assemble` runs, and refuses to continue if
one fails. They use training subjects only.

**These need your own check before use.** Read all 14 and correct any you
disagree with; they set the standard the teacher imitates.

## Manual review checklist

For each example in `review_sample.md`:

- [ ] **Title** says what to do in this step, and would tell it apart from the
  other steps of the same worksheet.
- [ ] **Title** is not a generic label ("Answer the question", "Complete task").
- [ ] **Done when** describes something the student can see they have
  produced, not a feeling ("you understand...") or a restatement of the task.
- [ ] **Done when** matches the size of the task (one sentence, a paragraph, a
  labelled diagram).
- [ ] **Done when** does not give the answer away ("you've written the value
  11", "filled the blank with the word scope"). No automatic check catches
  this one.
- [ ] **Split decision** is right: split only when there are two separate
  outputs, never for choose-and-justify or diagnose-and-mitigate.
- [ ] **Split point** falls where the second output begins, and each part
  makes sense on its own screen.
- [ ] **The chunk itself** is sensible. If the rule chunker cut it badly
  (instruction missing, two rows merged, a header as a chunk), note the
  worksheet id: that is a rule bug to fix, not a labelling problem.
- [ ] **The worksheet** reads like a real handout for its subject and level.

Suggested bar: if more than about 1 in 10 sampled examples fails any box,
fix the cause (prompt template, seed examples, or rules) and regenerate
rather than hand-patching rows.

## Known limits

- A split can only cut a chunk into consecutive runs of units. A chunk where
  the two deliverables are interleaved (instruction for both, then material
  for both) cannot be labelled as a split.
- The validator's two-deliverable and verb-first checks are heuristics. They
  can reject a good label, so skim `rejected.jsonl` for patterns.
- The real worksheets collected for the Phase 5 test set must never be placed
  in `work/` or used in any prompt here.
