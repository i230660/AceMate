# evaluation: baseline and comparison

**Offline, not part of the shipped system.** Nothing here is copied into the
Docker image or the Modal app (`evaluation/` is in `.dockerignore`). The
scripts only read and write local files. The model runs in a Colab notebook on
downloaded open weights; no model API is called anywhere.

## What is compared

| System | What it is |
|---|---|
| **rules** | The rule-based chunker alone. Rule titles, no "Done when", never splits. |
| **baseline** | Rules, then the small open model with 8 few-shot examples in the prompt. No training. |
| later: **finetuned** | The same model after LoRA fine-tuning, scored by the same script. |

Each system is scored on two sets:

- **simulated**: the whole steps in `data_gen/dataset/test.jsonl` (held-out
  subjects and layouts), each with a gold label.
- **real**: the worksheets you put in `evaluation/real_test/`. These have no
  gold labels.

## Steps

Run from the project directory, with the backend's virtual environment.

| # | Who | Action |
|---|---|---|
| 1 | you | Put 15-20 real worksheets in `evaluation/real_test/`: `.txt` files of pasted text, or photos (`.jpg`, `.png`) |
| 2 | script | `python -m evaluation.run prepare` writes `evaluation/work/bundle.zip` |
| 3 | you | Open `evaluation/baseline_runner.ipynb` in Colab (File > Upload notebook), set the runtime to T4 GPU, run all cells, upload `bundle.zip` when asked |
| 4 | you | Save the downloaded `responses.jsonl` as `evaluation/work/responses_baseline.jsonl` |
| 5 | script | `python -m evaluation.run report --name baseline` prints the comparison |
| 6 | you | Score the titles and "Done when" lines in `evaluation/work/review_baseline.md` |

`report` works without step 3 and then shows the rule-only system alone. If you
change the test set, the real worksheets or the seed examples, rerun `prepare`
and the notebook: saved answers are matched to prompts exactly.

## The real test set must stay unseen

The worksheets in `real_test/` must never appear in training data, in the
few-shot examples, or in any generation prompt. Do not copy them into
`data_gen/`, and do not paste them into an LLM when generating data. The
worksheet used to write seeds 1-3 (the HCI evidence worksheet) is not a valid
real test worksheet for that reason.

## Metrics

| Metric | Meaning | Sets |
|---|---|---|
| Validator pass rate | Share of final chunks passing every Phase 2 check | both |
| Chunks with model title + Done when | Share of final chunks where the model's answer was accepted, not the rule fallback | both |
| Model answers refused | Share of model answers the strict parser or the title rules turned down | both |
| of which bad format | Refused because the output was not exactly the JSON object | both |
| Split decision accuracy / precision / recall | Whether the model split the steps the gold label splits | simulated only |
| Split point exact | Among gold splits, share where the unit numbers match exactly | simulated only |

The report ends with the **simulated-to-real gap**: validator pass rate on the
simulated set minus the real set. A large positive gap means the simulated data
is easier than real worksheets, and scores on it overstate real performance.

Title and "Done when" quality cannot be measured automatically beyond the rule
checks. `review_<name>.md` lists the model's titles and "Done when" lines next
to the chunk text (and the gold label, on the simulated set) for you to score
0-2, including whether the "Done when" gives the answer away.

## Limits to keep in mind

- Split accuracy cannot be computed on real worksheets, because they have no
  gold labels. If you label a few by hand, that can be added.
- The simulated test set is small (a few dozen steps), so a difference of a few
  percentage points between systems is within noise.
- The parser is strict: a model that wraps its JSON in a code fence is counted
  as refused. That is intended; the "bad format" row shows how often it happens.
- Photos of worksheets with tables are chunked poorly, because OCR loses the
  column structure. Real-set scores on such photos reflect that rule-side
  weakness as much as the model.
