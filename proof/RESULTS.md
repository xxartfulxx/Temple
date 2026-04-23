# Temple Proof Results

This file is the committed summary of the strongest Temple benchmark evidence currently in the repo.

The raw generated run directories under `proof/results/` are ignored by Git, so this file exists to make the public repo self-explanatory.

## What These Results Mean

Temple has strong evidence of improving **effective reasoning performance** on the frozen benchmark.

That means:

- higher exact-answer accuracy
- fewer attempts on average
- lower time to correct answer

It does **not** mean:

- permanent human-style learning
- guaranteed wins on every real-world task
- final proof for all future Temple versions

## Benchmark Shape

These results come from a frozen benchmark with:

- `50` corpora
- `1000` exact-answer questions
- shared scoring
- shared model settings
- a declared `whole-pipeline-comparison`

For the fairness and audit details, see:

- [FAIRNESS_CHECKLIST.md](FAIRNESS_CHECKLIST.md)
- [BENCHMARK_AUDIT.md](BENCHMARK_AUDIT.md)
- [SCORING_RULES.md](SCORING_RULES.md)

## Audited Publication Baseline

This was the fairness-fixed publication-style benchmark proving the Temple method in the harness:

- Publication run id: `20260423-032041`
- Model: `gemma2:2b`
- Mode: `whole-pipeline-comparison`

Summary:

| Pipeline | Exact % | Sec / Correct | Correct / Min | Avg Attempts |
| --- | ---: | ---: | ---: | ---: |
| Temple | 90.4 | 0.423 | 141.80 | 1.27 |
| Baseline | 75.8 | 0.604 | 99.41 | 1.50 |

This established that the Temple method outperformed the baseline under the frozen audited benchmark.

## Real Installed Temple Runtime

After the runtime wrapper matured, the next question was more important:

> Does the actual installed Temple program preserve the benchmark win, or was the result limited to the earlier internal proof path?

To answer that, the benchmark was rerun with the Temple side routed through the **real installed Temple wrapper path**.

## Installed Runtime Repeated Runs: `gemma2:2b`

Batch id: `20260423-075506-repeat`  
Temple execution path: `installed-wrapper`  
Runs: `3`

| Pipeline | Exact % Mean | Sec / Correct Mean | Correct / Min Mean | Avg Attempts Mean |
| --- | ---: | ---: | ---: | ---: |
| Temple | 90.4 | 0.488 | 124.517 | 1.272 |
| Baseline | 76.1 | 0.495 | 122.561 | 1.505 |

Win summary:

- Temple won all primary metrics in `3/3` runs
- Temple won exact rate in `3/3` runs
- Temple won seconds per correct in `3/3` runs
- Temple won correct answers per minute in `3/3` runs

Interpretation:

- the installed Temple runtime preserved the benchmark advantage
- the win was stable across repeated frozen runs

## Installed Runtime Repeated Runs: `qwen2.5:1.5b`

Batch id: `20260423-083552-repeat`  
Temple execution path: `installed-wrapper`  
Runs: `2`

| Pipeline | Exact % Mean | Sec / Correct Mean | Correct / Min Mean | Avg Attempts Mean |
| --- | ---: | ---: | ---: | ---: |
| Temple | 51.7 | 0.860 | 69.779 | 1.998 |
| Baseline | 40.5 | 0.874 | 68.616 | 2.230 |

Win summary:

- Temple won all primary metrics in `2/2` runs
- Temple won exact rate in `2/2` runs
- Temple won seconds per correct in `2/2` runs
- Temple won correct answers per minute in `2/2` runs

Interpretation:

- the installed Temple runtime also preserved the advantage on a second model family

## Strongest Honest Claim

The strongest honest repo-level claim right now is:

> On the frozen Temple benchmark, the actual installed Temple runtime path repeatedly outperformed the no-Temple baseline on accuracy, attempts, and time-to-correct-answer across two tested local model families.

That is hard evidence that the idea works on this benchmark.

## How To Reproduce

From the repo root:

```bash
python3 proof/run.py --model gemma2:2b --publication-mode --installed-temple
python3 proof/repeat_runs.py --model gemma2:2b --runs 3 --publication-mode --installed-temple
python3 proof/repeat_runs.py --model qwen2.5:1.5b --runs 2 --publication-mode --installed-temple
```

Generated results will be written under:

```text
proof/results/
```

Those generated artifacts are not committed by default.

## Scope Limits

These results are strong, but the repo should stay honest:

- the benchmark corpora are synthetic and exact-answer oriented
- Temple is currently proven here as a local runtime-plus-benchmark system, not as a universal theory of AI learning
- broader product and benchmark work is still needed for code-generation proof, more datasets, and more runtime targets
