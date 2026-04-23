# Temple Troubleshooting

This guide is for the real things that can go wrong when installing or using Temple today.

It is intentionally practical:

- symptom
- likely cause
- what to do next

If you are not sure where to start, run:

```bash
temple --status
temple --doctor
```

Those two commands usually tell you whether the problem is:

- install state
- PATH / wrapper activation
- missing default target
- missing provider key
- missing compiler or upstream runtime

## Temple Does Not Seem To Be Active

### Symptom

You run `ollama ...` and it looks like raw Ollama is being used instead of Temple.

### Likely cause

One of these:

- Temple wrapper is not first on `PATH`
- shell startup has not been reloaded yet
- you are in a WSL command mode that does not pick up the same shell init as an interactive shell

### What to do

Run:

```bash
temple --status
temple --doctor
```

Then check:

- `Wrapper: ... (present)`
- `PATH prefers it: yes`

If `PATH prefers it: no`, open a new shell.

For plain WSL command mode, use the dedicated launcher directly:

```bash
/home/your-user/.temple/bin/temple-ollama run some-target "hello"
```

## Temple Installed, But `ollama run` Says No Active Model

### Symptom

Temple reports:

```text
Temple has no active model. Run `temple` first and choose one.
```

### Likely cause

Temple is installed, but no default target is stored and you did not pass an explicit target name.

### What to do

Either use an explicit target:

```bash
ollama run some-target "hello"
```

Or configure a default:

```bash
temple --discover-targets
```

Or type one manually:

```bash
temple --default-target some-target
```

## Temple Cannot Find A Real `ollama` Binary

### Symptom

Temple fails with a message like:

```text
Temple could not find a real `ollama` binary on PATH.
```

### Likely cause

- Ollama is not installed
- Ollama is not on `PATH`
- Temple can only see its own wrapper and not the upstream binary

### What to do

Check that Ollama itself works first:

```bash
ollama --version
```

Then rerun:

```bash
temple --doctor
```

If Ollama is installed but Temple still cannot find it, make sure the real Ollama binary is on `PATH` before the Temple install step runs.

## Temple Cannot Build The C Engine

### Symptom

Temple fails during install with a compiler error or says it cannot find a system C compiler.

### Likely cause

- no `cc`, `gcc`, or `clang`
- compiler exists but the environment is incomplete
- the system compiler cannot build `src/temple.c`

### What to do

Run:

```bash
temple --doctor
```

Then check whether a compiler is found.

Temple currently expects one of:

- `cc`
- `gcc`
- `clang`

If none are available, install one and rerun `temple`.

## Temple Welcome Screen Looks Wrong In The Terminal

### Symptom

The header opens lower than expected, or the setup screen layout feels cramped in your terminal.

### Likely cause

Terminal size, scroll position, or terminal rendering behavior.

### What to do

Try:

- enlarging the terminal window
- rerunning `temple`
- using `temple --help` for command-level access if the interactive screen feels awkward

Temple’s welcome UI is intentionally lightweight. If the shell UI is awkward in your terminal, the command flags are the reliable fallback.

## `temple --discover-targets` Finds Nothing

### Symptom

Temple says no targets were found.

### Likely cause

- the current adapter exposes no targets
- Ollama is installed but no local target has been pulled yet
- the upstream adapter is not responding properly

### What to do

Check the adapter directly:

```bash
ollama list
```

If that list is empty, Temple is not the problem. Pull a local target first, then rerun discovery.

If you already know the target name, you can skip discovery entirely:

```bash
temple --default-target some-target
```

## Hosted API Backend Says No Key Was Found

### Symptom

The proof harness exits saying no API key was found for `openai`, `xai`, or `anthropic`.

### Likely cause

No key is available from:

- the provider environment variable
- Temple’s user-level provider key store
- the optional key-file flag

### What to do

Preferred user-facing setup:

```bash
temple --configure-providers
temple --provider-status
```

You can also use env vars:

```bash
export OPENAI_API_KEY=...
export XAI_API_KEY=...
export ANTHROPIC_API_KEY=...
```

Then rerun the proof command.

## Provider Key Is Stored But The Wrong Provider Is Being Used

### Symptom

You thought you were testing Anthropic, but the run is clearly using a different backend.

### Likely cause

The selected backend flag does not match the configured provider you intended to test.

### What to do

Check the command explicitly:

```bash
python3 proof/run.py --backend anthropic --model claude-haiku-4-5-20251001
```

And confirm stored status:

```bash
temple --provider-status
```

Temple stores keys per provider. The selected backend still needs to match the provider you want to use.

## `temple --doctor` Reports PATH Does Not Prefer The Wrapper

### Symptom

Doctor says:

```text
[note] PATH does not currently prefer the Temple wrapper
```

### Likely cause

Your current shell session has not picked up the Temple PATH block yet, or another path entry wins first.

### What to do

Open a new shell.

If needed, inspect your shell startup file and confirm Temple’s PATH block is present.

If you need Temple immediately without changing the current shell state, use the dedicated launcher:

```bash
/home/your-user/.temple/bin/temple-ollama ...
```

## You Want To Remove Temple Cleanly

### Symptom

You want to back Temple out without manually deleting files.

### What to do

Run:

```bash
temple --uninstall
```

Or non-interactively:

```bash
temple --uninstall --yes
```

That removes:

- Temple user-space state under `~/.temple/`
- the user-space wrapper
- the Temple PATH block from `~/.bashrc`

## Still Stuck

If Temple still looks wrong after the basics:

1. run `temple --status`
2. run `temple --doctor`
3. if the problem is runtime routing, try:

```bash
TEMPLE_DEBUG=1 ollama run some-target "hello"
```

4. inspect the trace under:

```text
~/.temple/traces/
```

That usually tells you whether the problem is:

- Temple not active
- Temple active but misconfigured
- upstream adapter problem
- provider or key configuration problem
