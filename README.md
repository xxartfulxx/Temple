# Temple

Temple is a C-backed runtime layer that sits between input bytes and execution.

Its current job is simple:

> route requests through a Temple monolith and validation path, then measure whether that makes the system more correct and more efficient than a flat baseline.

Temple is created by **Debbie Peck**.  
The project is inspired by **Terry Davis**, **TempleOS**, and his idea of a direct **"motorbike" compiler**: fast, legible, structurally honest.
Temple was also developed through iterative implementation and hardening work done in collaboration with **OpenAI Codex**.

## Temple In One Minute

Temple has **two parts**.

| Part | What it does today | What it does not do |
| --- | --- | --- |
| Installed runtime | intercepts the local backend command, or runs a dedicated hosted-provider launcher, then runs the C Temple engine and hands execution to the selected adapter | it is not yet a universal adapter layer for every provider |
| Proof harness | runs frozen A/B benchmarks to check whether Temple actually improves accuracy and time-to-correct-answer | it is not the same thing as the installed runtime |

Right now:

- the **installed runtime core** can be installed on its own, even with no local adapter attached yet
- the **installed runtime** supports:
  - the local `ollama` wrapper path
  - dedicated hosted-provider launchers: `temple-openai`, `temple-xai`, `temple-anthropic`
- the **proof harness** can broaden across `ollama`, `openai`, `xai`, and `anthropic`
- the **runtime core** is in C: [src/temple.c](/home/debbi/projects/temple/src/temple.c)
- Python is used for install, setup, proof orchestration, and the current hosted-provider transport helper
- the local `ollama` hot path remains C-backed

## What Temple Is

Temple is:

- a runtime boundary
- a monolith-and-validation path
- a C engine with a thin setup layer around it
- a benchmarked attempt to improve useful throughput, not just raw tokens

Temple is **not**:

- a chat UI
- a general GUI app
- proof of universal AI learning
- proof that Temple wins on every task and backend

## What Works Today

### Installed runtime

The installed runtime currently does this:

1. compiles the Temple C engine
2. installs Temple into user space
3. attaches a local adapter only if one is available or requested
4. installs a wrapper for the current backend command
5. installs dedicated hosted-provider Temple launchers
6. routes normal requests through Temple first

Current installed runtime surface:

| Runtime path | Supported now | Notes |
| --- | --- | --- |
| Temple core only | yes | installs and works without a local adapter |
| `ollama` wrapper | yes | optional local adapter path |
| `temple-openai` | yes | installed launcher, provider key required |
| `temple-xai` | yes | installed launcher, provider key required |
| `temple-anthropic` | yes | installed launcher, provider key required |

### Proof harness

The proof harness currently supports these backends:

| Backend | Supported now | Notes |
| --- | --- | --- |
| `ollama` | yes | this is the real installed runtime proof path |
| `openai` | yes | proof harness plus installed `temple-openai`, API key required |
| `xai` | yes | proof harness plus installed `temple-xai`, API key required |
| `anthropic` | yes | proof harness plus installed `temple-anthropic`, API key required |

That distinction matters:

- **installed runtime support today**: local `ollama` plus dedicated hosted-provider launchers
- **installed runtime core today**: can install with no local adapter and attach one later
- **backend broadening in the proof harness**: the same providers can also be tested in frozen A/B runs

## What Is Proved Right Now

### Main claim: real installed Temple runtime

The strongest current local claim is the real installed Temple path, not an internal shortcut.

On the frozen benchmark with `gemma2:2b`, the repeated installed-runtime slice at [proof/results/20260423-182722-repeat/aggregate_summary.txt](/home/debbi/projects/temple/proof/results/20260423-182722-repeat/aggregate_summary.txt) shows:

- runs: `3`
- Temple execution path: `installed-wrapper`
- Temple won all primary metrics in `3/3` runs

Aggregate means from [aggregate_results.json](/home/debbi/projects/temple/proof/results/20260423-182722-repeat/aggregate_results.json):

- Temple: `98.0%` exact, `0.334s` per correct, `185.76` correct/min
- baseline: `88.2%` exact, `0.403s` per correct, `153.32` correct/min

That is the cleanest current proof that the installed C-backed Temple runtime can beat the no-Temple baseline on this benchmark.

### API broadening

Temple’s method has also been checked through the proof harness on major hosted APIs.

Current tiny 20-question broadening slices:

| Backend | Model | Temple | Baseline | Result |
| --- | --- | --- | --- | --- |
| OpenAI | `gpt-4.1-mini` | `20/20`, `0.988s/correct` | `18/20`, `1.666s/correct` | Temple won accuracy and speed |
| xAI | `grok-3-mini` | `20/20`, `7.265s/correct` | `18/20`, `12.333s/correct` | Temple won accuracy and speed |
| Anthropic | `claude-haiku-4-5-20251001` | `20/20`, `1.101s/correct` | `18/20`, `1.655s/correct` | Temple won accuracy and speed |
| Anthropic | `claude-sonnet-4-6` | `20/20`, `4.995s/correct` | `18/20`, `2.594s/correct` | Temple won accuracy, lost on speed |

Relevant result files:

- OpenAI: [summary](/home/debbi/projects/temple/proof/results/20260423-191706-openai-tiny20/openai_tiny20_summary.txt), [results](/home/debbi/projects/temple/proof/results/20260423-191706-openai-tiny20/openai_tiny20_results.json)
- xAI: [summary](/home/debbi/projects/temple/proof/results/20260423-192455-xai-tiny20/xai_tiny20_summary.txt), [results](/home/debbi/projects/temple/proof/results/20260423-192455-xai-tiny20/xai_tiny20_results.json)
- Anthropic Haiku: [summary](/home/debbi/projects/temple/proof/results/20260423-194336-anthropic-haiku-tiny20/anthropic_tiny20_summary.txt), [results](/home/debbi/projects/temple/proof/results/20260423-194336-anthropic-haiku-tiny20/anthropic_tiny20_results.json)
- Anthropic Sonnet: [summary](/home/debbi/projects/temple/proof/results/20260423-194028-anthropic-tiny20/anthropic_tiny20_summary.txt), [results](/home/debbi/projects/temple/proof/results/20260423-194028-anthropic-tiny20/anthropic_tiny20_results.json)

The honest reading is:

- Temple’s method broadens across multiple providers
- the proof harness broadening path is real
- the installed runtime claim is still narrower than the total benchmark story

## What Is Not Proved Yet

Temple does **not** currently prove:

- universal wins on every dataset
- universal wins on every model size
- permanent or human-style learning
- general production readiness on every machine
- that the installed runtime already supports every backend directly

That is why the repo keeps the runtime claim and the proof-harness broadening claim separate.

## Quick Start

### Requirements

- Python 3
- a C compiler such as `cc`, `gcc`, or `clang`
- local `ollama` only if you want the optional local adapter path

From the repo root:

```bash
./temple
```

Or, if `temple` is already on your `PATH`:

```bash
temple
```

Temple will:

- compile the C engine from [src/temple.c](/home/debbi/projects/temple/src/temple.c)
- explain the setup modes in the shell
- attach a local adapter if one is available or you ask for it
- install the runtime wrapper in user space
- install dedicated hosted-provider launchers in user space

Important:

- `temple` is the install and management command
- after install, normal day-to-day use is through `ollama ...` or one of the dedicated Temple launchers
- if no local adapter is present, Temple still installs its core and hosted launchers cleanly

### Setup modes

Temple does **not** silently inspect user targets by default.

You can choose:

- **passive install**: install Temple core without discovering adapter-exposed targets
- **discover and bind**: let Temple inspect the current adapter’s targets and help choose a default
- **manual default**: set a default target yourself without discovery
- **attach local adapter later**: `temple --attach-ollama`
- **attach or switch a local adapter command**: `temple --attach-adapter some-adapter`

Useful commands:

```bash
temple --help
temple --skip-discovery
temple --discover-targets
temple --list-targets
temple --attach-ollama
temple --attach-adapter some-adapter
temple --default-target gemma2:2b
temple --persistent-shell
temple --launcher-only
temple --hosted-transport auto
temple --hosted-transport helper
temple --hosted-transport native
temple --status
temple --doctor
temple --uninstall
temple --configure-providers
temple --provider-status
temple --set-provider-key openai
temple --clear-provider-key anthropic
```

Temple also lets the user choose whether install should be:

- **persistent shell**: Temple writes the documented PATH block so normal shells pick it up
- **launcher-only**: Temple installs cleanly but leaves shell startup files alone

Hosted runtime transport is also explicit:

- **auto**: Temple uses the available hosted-provider transport path
- **helper**: Temple uses the installed hosted transport helper explicitly
- **native**: Temple prefers a native hosted transport path and fails clearly until that path exists

### Using Temple after install

If you keep target names explicit:

```bash
ollama run some-target "hello"
```

If you let Temple store a default target:

```bash
ollama run "hello"
```

On plain WSL command mode, the most reliable direct launcher is:

```bash
/home/your-user/.temple/bin/temple-ollama run some-target "hello"
```

If no local adapter is attached yet, just use the hosted launchers and attach `ollama` later:

```bash
temple --attach-ollama
```

Or switch to another local adapter command:

```bash
temple --attach-adapter some-adapter
```

Hosted runtime adapters are also installed:

```bash
temple-openai run gpt-4.1-mini "hello"
temple-xai run grok-3-mini "hello"
temple-anthropic run claude-haiku-4-5-20251001 "hello"
```

In launcher-only mode, use the direct paths:

```bash
/home/your-user/.temple/bin/temple-openai run gpt-4.1-mini "hello"
/home/your-user/.temple/bin/temple-xai run grok-3-mini "hello"
/home/your-user/.temple/bin/temple-anthropic run claude-haiku-4-5-20251001 "hello"
```

You can inspect or change the hosted transport mode later:

```bash
temple --hosted-transport auto
temple --hosted-transport helper
temple --hosted-transport native
temple --status
```

If Temple is already installed and you run bare `temple`, it now shows the current installed state and the main management commands instead of behaving like a fresh install every time.

### Basic support commands

Temple now has a small operational support surface so users can inspect and recover the install cleanly:

```bash
temple --status
temple --doctor
temple --uninstall
```

What they do:

- `temple --status`: show the current install state, paths, default target, and configured hosted providers
- `temple --status`: show the current install state, paths, hosted launchers, default target, and configured hosted providers
- `temple --doctor`: run a health check and report hard failures or path problems clearly
- `temple --uninstall`: remove Temple from user space and clean up the shell PATH block

If something still feels wrong, read [TROUBLESHOOTING.md](/home/debbi/projects/temple/TROUBLESHOOTING.md).

If you want the clean zero-to-running path on a fresh machine, read [FRESH_INSTALL.md](/home/debbi/projects/temple/FRESH_INSTALL.md).

## How The Runtime Works

At a high level, the runtime shape is:

```text
input bytes -> Temple runtime -> monolith -> validation -> backend adapter -> execution -> output
```

Today, the installed live path is centered on:

```text
launcher -> C Temple engine -> local ollama adapter -> output
```

Hosted installed adapters currently look like:

```text
temple-openai / temple-xai / temple-anthropic -> C Temple engine -> installed provider transport helper -> provider API -> output
```

The important current boundary is:

- C owns the runtime core
- setup and install can live outside the hot path
- proof tooling is separate from normal runtime behavior
- hosted-provider transport mode is explicit
- hosted-provider transport is currently handled by an installed helper layer rather than the local `ollama` C-only transport

For the deeper contract, read [ARCHITECTURE.md](/home/debbi/projects/temple/ARCHITECTURE.md).

## Debugging

Temple debugging is opt-in.

To prove a local request passed through Temple:

```bash
TEMPLE_DEBUG=1 ollama run gemma2:2b "hello"
```

That writes a trace under:

```text
~/.temple/traces/
```

If you want fuller artifacts:

```bash
TEMPLE_DEBUG=1 TEMPLE_TRACE_LEVEL=full ollama run gemma2:2b "hello"
```

For the debugging model and future visual inspection direction, read [DEBUGGING.md](/home/debbi/projects/temple/DEBUGGING.md).

## Security Baseline

Temple is meant to stay simple and legible, not turn into a mystery box.

Current baseline:

- local control yes
- silent discovery no
- debug capture opt-in
- shell network no

In practice, that means:

- Temple should not inspect local targets unless the user chooses discovery
- Temple should not dump artifacts by default
- Temple should stay local-first and avoid hidden behavior

## What Temple Writes

Temple keeps its runtime state under:

```text
~/.temple/
```

That includes things like:

- `config.json`
- `bin/`
- `traces/`
- `runs/`
- `provider_keys.json`

The repo deliberately keeps only:

- code
- configs
- markdown summaries
- small sample proof data

It does **not** keep:

- full generated corpora
- full generated benchmark outputs

Those are regenerated locally.

## Reproducing The Proof

Regenerate the full local corpus set:

```bash
python3 proof/regenerate.py corpora
```

Run one local publication-mode benchmark on the installed Temple runtime:

```bash
python3 proof/regenerate.py run --model gemma2:2b --publication-mode --installed-temple
```

Run repeated local publication-mode benchmarks:

```bash
python3 proof/regenerate.py repeat --model gemma2:2b --runs 3 --publication-mode --installed-temple
```

Run API broadening directly through the proof harness:

```bash
python3 proof/run.py --backend openai --model gpt-4.1-mini
python3 proof/run.py --backend xai --model grok-3-mini
python3 proof/run.py --backend anthropic --model claude-haiku-4-5-20251001
```

For hosted providers, users can supply keys through environment variables or key-file flags:

- `OPENAI_API_KEY` or `--openai-key-file`
- `XAI_API_KEY` or `--xai-key-file`
- `ANTHROPIC_API_KEY` or `--anthropic-key-file`

Temple also has a user-level provider key store for people who want setup-managed access instead of loose repo secrets:

```bash
temple --configure-providers
temple --provider-status
```

Those keys are stored under:

```text
~/.temple/provider_keys.json
```

Environment variables still override the stored values.

Important:

- API broadening still lives in the proof harness for frozen A/B benchmarking
- the same hosted providers are now also available as installed runtime launchers

## Repo Guide

The short version:

- [temple](/home/debbi/projects/temple/temple) is the entry point
- [cli.py](/home/debbi/projects/temple/cli.py) installs and configures the runtime
- [src/temple.c](/home/debbi/projects/temple/src/temple.c) is the active runtime core
- [proof/run.py](/home/debbi/projects/temple/proof/run.py) is the benchmark harness
- [proof/repeat_runs.py](/home/debbi/projects/temple/proof/repeat_runs.py) runs repeated proof batches
- [proof/](/home/debbi/projects/temple/proof) holds the benchmark, audit material, and results summaries

For a map of the rest of the repo, read [REPO_MAP.md](/home/debbi/projects/temple/REPO_MAP.md).

## Production Direction

Temple is in a strong prototype phase, not a finished general runtime release.

The next work is:

- cross-machine install hardening
- clearer adapter contracts
- stronger structured debugging
- optional visual trace inspection outside the hot path
- decoupling install from local `ollama` so hosted-provider launchers can stand fully on their own

The repo now also includes a small GitHub Actions CI pipeline that runs:

- Python compile checks
- a direct C compile check for `src/temple.c`
- the Temple contract test suite

Read:

- [PRODUCTION.md](/home/debbi/projects/temple/PRODUCTION.md)
- [ARCHITECTURE.md](/home/debbi/projects/temple/ARCHITECTURE.md)
- [DEBUGGING.md](/home/debbi/projects/temple/DEBUGGING.md)
- [FRESH_INSTALL.md](/home/debbi/projects/temple/FRESH_INSTALL.md)
- [TROUBLESHOOTING.md](/home/debbi/projects/temple/TROUBLESHOOTING.md)
- [proof/RESULTS.md](/home/debbi/projects/temple/proof/RESULTS.md)
