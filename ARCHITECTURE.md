# Temple Architecture Contract

Temple is a runtime substrate with a lean native core.

The current proof target is local LLM execution, but Temple is not defined by a single model backend. The runtime contract exists so the project can grow without turning into a slow pile of wrappers.

## Core Idea

Temple sits between input bytes and execution.

The Temple path is:

```text
input bytes -> Temple runtime -> monolith -> validation -> backend adapter -> execution -> output
```

Today the execution target is `ollama`, but the contract is broader than that.

## Runtime Contract

The hot path must stay lean.

### What belongs in the native runtime core

The C engine is responsible for:

- accepting input bytes
- building the monolith representation
- validating Temple structural invariants
- emitting the execution payload consumed by the backend adapter
- returning machine-readable errors when validation or payload generation fails

Current implementation:

- [src/temple.c](/home/debbi/projects/temple/src/temple.c)

Relevant entry points:

- `runtime`
- `runtime-payload`

## What does not belong in the hot path

These may exist elsewhere in the system, but they must not silently creep into the request hot path:

- Python request processing
- benchmark-only instrumentation
- per-request snapshot dumps by default
- interactive prompts
- repo-specific retrieval logic
- ELF generation
- linker logic
- compiler backend work unrelated to the active runtime request

Temple may eventually become a fuller compiler system, but that is a separate goal from the lean runtime.

## Allowed Non-Hot-Path Responsibilities

Setup and orchestration may be handled outside the runtime core.

That includes:

- installation and bootstrap
- dependency detection
- shell integration
- benchmark orchestration
- offline report generation
- optional debug tooling

Current implementation:

- [cli.py](/home/debbi/projects/temple/cli.py)
- [proof/run.py](/home/debbi/projects/temple/proof/run.py)
- [proof/repeat_runs.py](/home/debbi/projects/temple/proof/repeat_runs.py)

## Backend Adapter Boundary

Temple should treat execution backends as adapters, not as identity.

That means the runtime should be able to front:

- local LLM APIs
- local inference daemons
- future non-LLM engines
- other execution targets where a Temple monolith/validation step is useful

The backend adapter is allowed to:

- translate Temple payloads into backend-specific requests
- transport bytes to the target runtime
- return structured success or failure

The backend adapter is not allowed to redefine Temple's runtime invariants.

## Current Live Shape

Today the installed runtime path is:

```text
shell wrapper -> C Temple engine -> curl -> Ollama API -> jq response extraction
```

In this shape:

- Python is used for setup and installation
- Python is not in the live request hot path
- the C engine owns monolith construction and validation

Relevant files:

- [cli.py](/home/debbi/projects/temple/cli.py)
- [src/temple.c](/home/debbi/projects/temple/src/temple.c)

## Current Limitations

Temple is not yet production-ready across machines.

Known gaps:

- Linux-first assumptions in install paths and shell integration
- backend integration currently centered on `ollama`
- adapter transport is still shell-based rather than a dedicated native transport layer
- debugging is functional but not yet structured enough for deep operational use

## Production Direction

The next step is not to bloat the runtime.

The next step is to harden the boundary:

1. keep the C core small
2. define a stable backend adapter contract
3. make installation repeatable on other machines
4. add structured debugging and optional visual inspection outside the hot path
5. keep proof tooling honest and separate from runtime behavior

## Design Rule

If a new feature makes Temple slower, more stateful, or more backend-specific, it must justify why it belongs in the hot path at all.
