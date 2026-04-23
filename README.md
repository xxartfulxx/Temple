# Temple

Temple is a background compiler/runtime layer for local LLM use.

Its core claim is simple:

> If requests and context are routed through a Temple-style monolith and validation path before model execution, the system can reach correct answers faster and more reliably than a flat baseline.

Temple is created by **Debbie Peck**.  
It is inspired by **Terry Davis**, **TempleOS**, and the idea of a **"magical" compiler**.

## What Temple Is

Temple is not a chatbot UI and not a benchmark shell.

Temple is a small runtime that sits in front of your normal local model command so the model path goes through Temple first instead of the direct path.

Today, Temple has two parts:

- the **runtime**: a small background wrapper in front of `ollama`
- the **proof harness**: a frozen benchmark that measures whether the Temple method actually wins

## What Temple Is Not

Temple is not:

- a general-purpose GUI
- a build system
- a direct claim of permanent AI learning
- proof that Temple wins on every task everywhere

Temple is currently a proof-backed runtime prototype with a serious benchmark story.

## Current Status

Temple currently works like this:

1. Run `temple`
2. Temple detects the local runtime and lets you choose a default model
3. Temple installs a wrapper in `~/.local/bin/ollama`
4. In normal shells, your `ollama` calls route through Temple first

Temple keeps global state in:

```text
~/.temple/
```

including:

- `config.json`
- `runs/`

Temple currently targets `ollama` because that is the local proof target. The broader goal is a more general compiler/runtime layer in front of local model execution.

## Why This Repo Exists

This repo exists to answer one question honestly:

> Does Temple actually improve model performance, or is it just an idea that sounds good?

That is why the proof material lives in this repo beside the runtime itself.

## Evidence Snapshot

The strongest committed proof summary is in [proof/RESULTS.md](proof/RESULTS.md).

At the moment, the best repeated runs on the **real installed Temple runtime path** show:

### `gemma2:2b` on the frozen benchmark

- `3/3` repeated runs: Temple won all primary metrics
- Temple exact rate mean: `90.4%`
- Baseline exact rate mean: `76.1%`
- Temple seconds per correct mean: `0.488`
- Baseline seconds per correct mean: `0.495`

### `qwen2.5:1.5b` on the frozen benchmark

- `2/2` repeated runs: Temple won all primary metrics
- Temple exact rate mean: `51.7%`
- Baseline exact rate mean: `40.5%`
- Temple seconds per correct mean: `0.860`
- Baseline seconds per correct mean: `0.874`

This is strong evidence that the Temple method survives contact with the real installed runtime path, not just an internal prototype.

The scope is still important:

- this is strong proof on the frozen benchmark
- it is not yet universal proof for every dataset and workflow

## Quick Start

Prerequisites:

- Python 3
- Ollama installed and running locally
- at least one local model already pulled

From the repo root:

```bash
./temple
```

If you have installed `temple` on your `PATH`, you can just run:

```bash
temple
```

Temple will:

- detect the real local runtime
- list installed models
- let you choose the Temple default model
- install the wrapper in `~/.local/bin/ollama`
- update `~/.bashrc` if needed so normal shells pick that wrapper up

After that, open a new shell and use `ollama` normally:

```bash
ollama run "hello"
ollama run qwen2.5:1.5b "override the Temple default for this call"
```

Run `temple` again any time to switch the default Temple model.

## How Temple Works

At runtime, Temple currently uses this flow:

```text
input bytes -> Temple monolith -> validation -> model -> output
```

Temple does **not** read your local project files by default in the installed runtime path. It compiles the request bytes that are sent through it and records run artifacts under `~/.temple/runs/`.

The richer structured retrieval experiments live in the proof harness.

## Proof, Fairness, And Reproducibility

If you want the proof story, read these first:

- [proof/RESULTS.md](proof/RESULTS.md)
- [proof/FAIRNESS_CHECKLIST.md](proof/FAIRNESS_CHECKLIST.md)
- [proof/BENCHMARK_AUDIT.md](proof/BENCHMARK_AUDIT.md)
- [proof/SCORING_RULES.md](proof/SCORING_RULES.md)
- [proof/README.md](proof/README.md)

Important note:

- generated benchmark runs are written under `proof/results/`
- that directory is ignored by Git on purpose
- the committed markdown files in `proof/` are the durable repo-facing summary of what was run and what it proved

## Repo Guide

For a quick map of the codebase, see [REPO_MAP.md](REPO_MAP.md).

The short version:

- `temple` is the entry point
- `cli.py` configures the runtime and installs the wrapper
- `temple_upstream.py` is the installed interception path
- `proof/` contains the frozen benchmark and audit material
- `src/` and `benchmarks/` preserve the earlier monolith-first prototype work

## Current Limitations

Temple is promising, but the repo should be honest about where it is today:

- the installed runtime currently fronts `ollama`
- the strongest proof uses synthetic frozen corpora designed for exact-answer evaluation
- the proof harness is stronger than the day-to-day runtime feature surface
- Temple has strong evidence of improved effective reasoning on the frozen benchmark, but not universal proof yet

## Credits

Temple is created by **Debbie Peck**.

Temple is inspired by **Terry Davis**, **TempleOS**, and the idea of a **"magical" compiler**.
