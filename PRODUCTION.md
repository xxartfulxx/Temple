# Temple Production Hardening Plan

This document is about getting Temple from "proven prototype" to "repeatable runtime on other machines."

It is intentionally stricter than the benchmark story.

## Goal

Temple should install cleanly, run predictably, and fail legibly on machines other than the development box.

That means:

- reproducible install
- explicit dependency checks
- stable runtime layout
- structured debugging
- a clear boundary between core runtime and backend adapters

## Production Requirements

Temple should be considered production-ready only when it has all of the following.

### 1. Stable runtime contract

Required:

- documented C hot-path ownership
- documented adapter boundary
- no hidden Python in request execution
- no benchmark-only behavior in normal runtime mode

Today that means being explicit about two different installed shapes:

- local `ollama` runtime path: C-backed end to end
- hosted-provider installed launchers: C engine plus documented transport helper

See [ARCHITECTURE.md](/home/debbi/projects/temple/ARCHITECTURE.md).

### 2. Repeatable install

Required:

- one documented install path for fresh Linux machines
- non-interactive install mode
- explicit dependency detection with actionable errors
- no silent shell mutation outside documented config writes

Current install code:

- [cli.py](/home/debbi/projects/temple/cli.py)

### 3. Stable runtime state layout

Required:

- defined purpose for each file under `~/.temple/`
- compatibility policy for config changes
- clear separation between durable config and ephemeral debug artifacts

Current runtime state includes:

- `config.json`
- `runtime.env`
- `installed_models.txt`
- `bin/temple_engine`
- `runs/`

### 4. Structured debugging

Required:

- opt-in debug mode
- structured event or trace output
- stable error codes or error classes
- a path to visual inspection that does not bloat the hot path

See [DEBUGGING.md](/home/debbi/projects/temple/DEBUGGING.md).

### 5. Backend portability

Required:

- Temple runtime semantics do not depend on Ollama-specific assumptions
- backend adapters are documented as replaceable
- adapter-specific dependencies are isolated from the core runtime contract

## Current State

Temple is already in a stronger place than before:

- the primary local request hot path no longer depends on Python
- benchmark evidence exists on the real installed path
- the C engine is the active runtime core
- fresh-home install simulation has succeeded end to end
- user-facing support commands now exist for install inspection and cleanup:
  - `temple --status`
  - `temple --doctor`
  - `temple --uninstall`
- shell persistence is now explicit and reversible:
  - persistent shell mode
  - launcher-only mode
- hosted transport mode is now explicit and inspectable:
  - auto
  - helper
  - native
- opt-in trace output already exists through:
  - `TEMPLE_DEBUG=1`
  - `TEMPLE_TRACE_LEVEL=full`
- dedicated hosted-provider installed launchers now exist:
  - `temple-openai`
  - `temple-xai`
  - `temple-anthropic`

Temple is not yet fully hardened because:

- install is Linux-shell-specific
- local adapter switching is still built around `ollama`-compatible command shapes today
- hosted-provider transport currently resolves to helper mode unless a future native path exists
- hosted-provider native mode is exposed honestly but not yet implemented
- there is no dedicated visual inspection workflow yet

## Recommended Order Of Work

### Stage 1: lock the current contract

- keep C hot path fixed
- document the adapter boundary
- remove stale docs that describe the old Python interception path

### Stage 2: harden installation

- add a non-interactive install mode
- add a dependency report command
- make shell integration explicit and reversible
- publish a fresh-install guide that covers persistent shell vs launcher-only
- document Linux-first support clearly

### Stage 3: harden observability

- keep `TEMPLE_DEBUG=1` opt-in
- emit structured trace files only when requested
- define a trace schema
- add a simple trace viewer outside the hot path

### Stage 4: generalize backend support

- define the adapter request/response contract
- isolate Ollama-specific behavior
- keep hosted-provider launchers truthful and documented
- broaden local adapter attach/switch beyond `ollama`-compatible command shapes
- decide whether hosted-provider transport should stay helper-based or move into a native HTTPS path

### Stage 5: package for other machines

- smoke-test install on clean machines
- publish a minimal setup guide
- publish troubleshooting steps with concrete failure modes

## Non-Goals

These are not required for production readiness of the runtime:

- building a custom linker
- emitting ELF directly from Temple
- self-hosting the full native toolchain
- a large GUI

Those may be future projects, but they are not prerequisites for a useful, fast Temple runtime.

## Release Standard

A public release should only claim:

- what backend and operating-system shape is actually supported
- what benchmark scope was actually tested
- what part of the system is runtime versus proof tooling

Temple will be stronger if the release claims stay narrower than the ambition.
