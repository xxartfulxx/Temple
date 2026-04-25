# Temple Proof Harness

This harness measures whether Temple gets to exact correct answers faster than a flat baseline on the same corpus with the same Ollama model.

For the committed summary of what the strongest current runs actually showed, read [RESULTS.md](RESULTS.md) first.

In installed-runtime mode, the Temple side now routes through the compiled C engine from `src/temple.c`, with the wrapper layer handling setup and orchestration around it.

The repo keeps only a small committed sample corpus set in `proof/sample_corpora/`.

The full benchmark corpus set is deterministic and can be regenerated locally with:

```bash
python3 proof/regenerate.py corpora
```

## What changes between pipelines

- `baseline`: flat chunking, plain tf-idf retrieval, no structural expansion
- `temple`: whole-corpus structural pass first, section-aware chunks, entity links, neighbor expansion, and section summaries

Both pipelines use the same local Ollama model for answering.

## Primary metric

`seconds_per_exact_correct`

Temple only wins if it improves exact correctness while also reducing the time required to reach those exact correct answers.

## Run

```bash
python3 proof/regenerate.py run --model qwen2.5:0.5b
```

To test the real installed Temple runtime path instead of the internal proof shortcut:

```bash
python3 proof/regenerate.py run --model gemma2:2b --publication-mode --installed-temple
```

To repeat the frozen benchmark and aggregate stability over multiple runs:

```bash
python3 proof/regenerate.py repeat --model gemma2:2b --runs 3 --publication-mode --installed-temple
```

Results are written to:

- `proof/results/<run_id>/summary.txt`
- `proof/results/<run_id>/report.html`
- `proof/results/<run_id>/results.json`

Repeat batches are written to:

- `proof/results/<batch_id>-repeat/aggregate_summary.txt`
- `proof/results/<batch_id>-repeat/aggregate_results.json`

## One-Page Proof Site

A public-facing one-page proof site now lives under:

- `proof/site/index.html`

To serve it locally:

```bash
python3 proof/serve_site.py
```

Then open:

```text
http://127.0.0.1:8088
```

The site is intentionally public-safe:

- it shows scaling-proof claims at roughly 10k and 100k train examples
- it shows fairness and audit posture
- it does not expose a public live runtime or control plane
- it does not disclose the private live runtime details

## Current benchmark shape

The committed sample corpora and the regenerated full corpora are synthetic and exact-answer on purpose. They are designed to test retrieval, cross-reference handling, and answer precision before we scale up to larger or noisier corpora.
