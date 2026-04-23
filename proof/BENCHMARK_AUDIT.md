# Benchmark Audit

## Scope

This benchmark is a `whole-pipeline-comparison`.

That means we are comparing two complete end-to-end methods on the same frozen corpus and the same frozen question set:

- `baseline`: flat chunking plus plain retrieval
- `temple`: whole-corpus structural pass plus Temple retrieval/context assembly

This is not an equal-budget ablation of internal retrieval settings. The methods are allowed to differ internally because the claim under test is that the full Temple method outperforms the full baseline method.

## Publication Run

- Run id: `20260423-032041`
- Model: `gemma2:2b`
- Publication mode: `true`
- Benchmark mode: `whole-pipeline-comparison`
- Result summary: `/home/debbi/projects/temple/proof/results/20260423-032041/summary.txt`
- HTML report: `/home/debbi/projects/temple/proof/results/20260423-032041/report.html`
- Metadata: `/home/debbi/projects/temple/proof/results/20260423-032041/RUN_METADATA.json`
- Per-question logs: `/home/debbi/projects/temple/proof/results/20260423-032041/per_question_logs.jsonl`

## Frozen Corpus And Question Set

- Source corpus directory: `/home/debbi/projects/temple/proof/corpora/`
- Freeze manifest: `/home/debbi/projects/temple/proof/publication_freeze.json`
- Total corpora: `50`
- Total questions: `1000`
- Frozen question-set identifier: `6a752cdc882a8dd8e9f4b06306201c94a8e1c7455737ae33238561eaf3037147`

Publication mode verifies that:

- benchmark mode matches the freeze manifest
- total corpora and total questions match the freeze manifest
- every frozen corpus filename, hash, corpus id, and question count matches
- the question-set identifier matches exactly

If any of those checks fail, the publication run stops.

## Question Order

Both pipelines answer the exact same questions in the exact same corpus/question order.

The deterministic order is:

- corpora sorted by corpus id
- questions kept in their frozen stored order inside each corpus file

No questions are dropped, skipped, or hand-picked after seeing results.

## Model Settings

Both pipelines use the same model call settings:

- model: `gemma2:2b`
- temperature: `0`
- context limit: `4096`
- timeout: `120` seconds
- max attempts per question: `3`

The publication run also records:

- model digest
- Ollama version
- run timestamp
- benchmark mode
- order-control method
- timing policy

These are stored in `/home/debbi/projects/temple/proof/results/20260423-032041/RUN_METADATA.json`.

## Prompting

Both pipelines use the same answer instruction style:

- answer using only the provided context
- copy the answer exactly when possible
- return `UNKNOWN` if the answer is missing
- output only the answer text

The method difference is the retrieved context payload:

- `baseline` receives flat retrieved chunks
- `temple` receives Temple-built structured context, including Temple-derived summaries and neighborhood/section information

Because this benchmark is declared as a `whole-pipeline-comparison`, that difference is intentional and disclosed, not hidden.

## Retrieval And Indexing

Both pipelines use the same frozen source corpus, but not the same internal retrieval/index implementation.

That is acceptable here because the benchmark target is the full method, not a same-budget retrieval ablation.

The fairness requirement is disclosure and stability:

- the raw corpus is shared
- the question set is shared
- model settings are shared
- scoring is shared
- timing categories are shared
- each pipeline's internal retrieval method is fixed for the full publication run

## Timing Method

Timing is split into two measured categories:

- `ingest`: chunk building plus index building for every corpus
- `query`: retrieval plus context rendering plus prompt rendering plus model call plus parsing/scoring for every attempt

Excluded from timing:

- one shared warmup model call before timing
- metadata writing
- report rendering
- audit file writing

The publication summary therefore reports:

- ingest seconds
- query seconds
- total seconds
- average attempts
- seconds per correct answer
- correct answers per minute

## Order-Control Method

To reduce first/second run bias:

- one unmeasured warmup call is executed before timing
- pipeline order alternates by corpus index

So one corpus is evaluated:

- `baseline`, then `temple`

and the next corpus is evaluated:

- `temple`, then `baseline`

The full per-corpus order is stored in `/home/debbi/projects/temple/proof/results/20260423-032041/RUN_METADATA.json`.

## Scoring Summary

Scoring is exact-match after shared automated parsing and normalization.

- the first non-empty output line is used
- surrounding whitespace is trimmed
- surrounding single or double quotes are stripped
- the normalized model output is compared to the normalized expected answer

`UNKNOWN`, malformed output, empty output, and wrong answers all remain failures unless they normalize exactly to the expected answer.

The full scoring rules are documented in `/home/debbi/projects/temple/proof/SCORING_RULES.md`.

## Auditability

For every question and for both pipelines, the publication run persists:

- question id
- pipeline
- raw model output
- normalized output
- retrieved context
- full prompt sent to the model
- score result
- timing components
- attempt-by-attempt retrieval and prompt data

This yields `2000` audit rows for the publication run:

- `1000` questions
- `2` pipelines

Audit samples are available at:

- `/home/debbi/projects/temple/proof/results/20260423-032041/AUDIT_SAMPLES.md`
- `/home/debbi/projects/temple/proof/AUDIT_SAMPLES.md`

## How To Rerun

From the repo root:

```bash
python3 proof/build_corpora.py
python3 proof/run.py --model gemma2:2b --publication-mode
```

Expected behavior:

- the corpus/question freeze is checked before the run begins
- the benchmark writes a new result directory under `/home/debbi/projects/temple/proof/results/`
- the same kind of artifacts are produced: summary, report, metadata, audit samples, and per-question logs

## Publication Verdict Basis

This benchmark is fair enough to publish if the reader is told the truth about what it is:

- a frozen
- auditable
- reproducible
- whole-pipeline comparison

It should not be described as:

- an equalized internal retrieval comparison
- a same-context-budget ablation
- a proof that Temple wins under every possible benchmark design
