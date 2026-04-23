# Temple Proof Results

This file is the stable repo-facing summary of what Temple has proved so far.

The raw generated run directories under `proof/results/` are ignored by Git. This file exists so the repo still explains itself clearly.

## What These Results Mean

Temple currently has evidence for two related claims:

1. the **real installed Temple runtime path** can beat a flat baseline on the frozen local benchmark
2. the **Temple method** also broadens through multiple hosted API backends in the proof harness

That does **not** mean:

- Temple wins everywhere
- Temple has universal proof of learning
- every provider or model family behaves the same way
- the installed runtime already supports every API backend directly

## Benchmark Shape

The main local benchmark is a frozen exact-answer benchmark with:

- `50` corpora
- `1000` questions
- shared scoring
- shared model settings
- a declared `whole-pipeline-comparison`

For the audit and fairness rules, see:

- [FAIRNESS_CHECKLIST.md](/home/debbi/projects/temple/proof/FAIRNESS_CHECKLIST.md)
- [BENCHMARK_AUDIT.md](/home/debbi/projects/temple/proof/BENCHMARK_AUDIT.md)
- [SCORING_RULES.md](/home/debbi/projects/temple/proof/SCORING_RULES.md)

## Strongest Local Installed-Runtime Result

The strongest current local result is the repeated installed-runtime slice for `gemma2:2b`:

- batch id: `20260423-182722-repeat`
- Temple execution path: `installed-wrapper`
- runs: `3`

Source files:

- [aggregate_summary.txt](/home/debbi/projects/temple/proof/results/20260423-182722-repeat/aggregate_summary.txt)
- [aggregate_results.json](/home/debbi/projects/temple/proof/results/20260423-182722-repeat/aggregate_results.json)

Aggregate means:

| Pipeline | Exact % Mean | Sec / Correct Mean | Correct / Min Mean |
| --- | ---: | ---: | ---: |
| Temple | 98.0 | 0.334 | 185.76 |
| Baseline | 88.2 | 0.403 | 153.32 |

Win summary:

- Temple won all primary metrics in `3/3` runs
- Temple won exact rate in `3/3` runs
- Temple won seconds per correct in `3/3` runs
- Temple won correct answers per minute in `3/3` runs

Interpretation:

- the installed C-backed Temple runtime preserved the benchmark win
- this is the strongest current repo-level local claim

## Additional Local Evidence

Temple also previously won repeated installed-runtime runs on `qwen2.5:1.5b`.

That second-family evidence still matters, but the `gemma2:2b` repeated slice above is the current strongest local summary to cite first.

## API Broadening

Temple’s method has also been checked through hosted providers in the proof harness.

These are **not** installed-runtime claims. They are proof-harness backend broadening checks.

### OpenAI

Run:

- [openai_tiny20_summary.txt](/home/debbi/projects/temple/proof/results/20260423-191706-openai-tiny20/openai_tiny20_summary.txt)
- [openai_tiny20_results.json](/home/debbi/projects/temple/proof/results/20260423-191706-openai-tiny20/openai_tiny20_results.json)

Model: `gpt-4.1-mini`

| Pipeline | Exact | Sec / Correct |
| --- | ---: | ---: |
| Temple | 20/20 | 0.988 |
| Baseline | 18/20 | 1.666 |

Result: Temple won accuracy and speed.

### xAI

Run:

- [xai_tiny20_summary.txt](/home/debbi/projects/temple/proof/results/20260423-192455-xai-tiny20/xai_tiny20_summary.txt)
- [xai_tiny20_results.json](/home/debbi/projects/temple/proof/results/20260423-192455-xai-tiny20/xai_tiny20_results.json)

Model: `grok-3-mini`

| Pipeline | Exact | Sec / Correct |
| --- | ---: | ---: |
| Temple | 20/20 | 7.265 |
| Baseline | 18/20 | 12.333 |

Result: Temple won accuracy and speed.

### Anthropic

Fast-tier result:

- [anthropic_tiny20_summary.txt](/home/debbi/projects/temple/proof/results/20260423-194336-anthropic-haiku-tiny20/anthropic_tiny20_summary.txt)
- [anthropic_tiny20_results.json](/home/debbi/projects/temple/proof/results/20260423-194336-anthropic-haiku-tiny20/anthropic_tiny20_results.json)

Model: `claude-haiku-4-5-20251001`

| Pipeline | Exact | Sec / Correct |
| --- | ---: | ---: |
| Temple | 20/20 | 1.101 |
| Baseline | 18/20 | 1.655 |

Result: Temple won accuracy and speed.

Higher-capability slower-tier result:

- [anthropic_tiny20_summary.txt](/home/debbi/projects/temple/proof/results/20260423-194028-anthropic-tiny20/anthropic_tiny20_summary.txt)
- [anthropic_tiny20_results.json](/home/debbi/projects/temple/proof/results/20260423-194028-anthropic-tiny20/anthropic_tiny20_results.json)

Model: `claude-sonnet-4-6`

| Pipeline | Exact | Sec / Correct |
| --- | ---: | ---: |
| Temple | 20/20 | 4.995 |
| Baseline | 18/20 | 2.594 |

Result: Temple won accuracy, but lost on speed.

## Strongest Honest Claim

The strongest honest repo-level claim right now is:

> On the frozen Temple benchmark, the real installed C-backed Temple runtime repeatedly beat the no-Temple baseline on the tested local `gemma2:2b` slice, and the Temple method also showed successful backend broadening across OpenAI, xAI, and Anthropic in proof-harness API checks.

That is meaningful evidence.

It is still narrower than a universal product claim.

## How To Reproduce

From the repo root:

```bash
python3 proof/regenerate.py corpora
python3 proof/regenerate.py repeat --model gemma2:2b --runs 3 --publication-mode --installed-temple
python3 proof/run.py --backend openai --model gpt-4.1-mini
python3 proof/run.py --backend xai --model grok-3-mini
python3 proof/run.py --backend anthropic --model claude-haiku-4-5-20251001
```

Hosted API runs require the appropriate provider key.

## Scope Limits

The repo should stay honest:

- the main frozen corpora are synthetic and exact-answer oriented
- the local installed runtime claim is currently strongest on the `ollama` path
- API broadening lives in the proof harness, not yet in the installed runtime surface
- Temple has strong evidence here, but not universal proof for every workflow or runtime target
