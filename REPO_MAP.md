# Repo Map

This file explains the major parts of the Temple repo so a new reader can orient quickly.

## Read These First

If you want the shortest path to understanding the project:

1. [README.md](README.md)
2. [proof/RESULTS.md](proof/RESULTS.md)
3. [proof/BENCHMARK_AUDIT.md](proof/BENCHMARK_AUDIT.md)
4. [proof/FAIRNESS_CHECKLIST.md](proof/FAIRNESS_CHECKLIST.md)

## Runtime

### `temple`

The user entry point.

- launches the Temple configurator/runtime setup
- keeps the surface small on purpose

### `cli.py`

The Temple configurator.

- detects the real local runtime
- compiles the C Temple engine from `src/temple.c`
- lists available models
- stores Temple global config
- installs the wrapper into `~/.local/bin/`
- prints the Temple startup banner

### `temple_upstream.py`

The installed Temple interception path.

- runs when normal `ollama` usage is routed through Temple
- resolves the active model/runtime path
- invokes the compiled C engine to build and validate the Temple monolith
- forwards the validated monolith to the configured model runtime
- records run snapshots under `~/.temple/runs/`

## Proof

### `proof/run.py`

Single-run benchmark harness.

- compares `baseline` vs `temple`
- supports the frozen publication benchmark
- can also route the Temple side through the real installed Temple wrapper

### `proof/repeat_runs.py`

Repeated-run aggregate proof harness.

- reruns the frozen benchmark multiple times
- computes win counts and aggregate means
- helps separate stable wins from one-off luck

### `proof/publication_freeze.json`

The freeze manifest for the publication benchmark.

- corpus list
- hashes
- question-set identifier

### `proof/RESULTS.md`

Committed summary of the strongest current evidence.

This is the best place to start if you want to know what Temple has actually proven so far.

### `proof/BENCHMARK_AUDIT.md`

Detailed benchmark design and fairness disclosure.

### `proof/FAIRNESS_CHECKLIST.md`

Publication-oriented fairness checklist.

### `proof/SCORING_RULES.md`

Exact scoring and normalization rules.

### `proof/results/`

Generated run artifacts.

This directory is intentionally ignored by Git. It is meant for local reruns and audit artifacts, not committed repo content.

## Earlier Prototype Work

### `src/temple.c`

The live C Temple engine.

This is the runtime monolith/validation engine used by the installed Temple wrapper.

### `benchmarks/`

Earlier benchmark and prototype pipeline work from the monolith-first phase.

## Other Directories

### `tasks/`

Task examples and earlier runtime experiments.

### `.temple/`

Generated local runtime state for this workspace.

Ignored by Git.

### `output/`, `snapshots/`

Generated artifacts from earlier prototype phases.

Ignored by Git.

## Working Mental Model

There are really two products in this repo:

- the **Temple runtime**
- the **Temple proof**

The runtime is the thing people use.
The proof is the thing that tells us whether the runtime idea is actually winning.
