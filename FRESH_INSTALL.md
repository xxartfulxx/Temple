# Fresh Install Guide

This is the shortest honest path for a brand-new Temple install on a clean Linux or WSL user account.

Temple is currently **Linux/WSL-first**.

The installed runtime currently gives you:

- Temple core, even if no local adapter is attached yet
- the local `ollama` wrapper path
- dedicated hosted-provider launchers:
  - `temple-openai`
  - `temple-xai`
  - `temple-anthropic`

## Requirements

You need:

- Python 3
- a system C compiler such as `cc`, `gcc`, or `clang`
- local `ollama` only if you want the optional local adapter path

## Install Temple

From the repo root:

```bash
./temple
```

Or, if `temple` is already on your `PATH`:

```bash
temple
```

Temple will:

1. detect whether a local adapter is available
2. build the C engine from [src/temple.c](/home/debbi/projects/temple/src/temple.c)
3. ask how you want discovery handled
4. ask how you want shell persistence handled
5. ask how you want hosted launchers to transport requests
6. install the user-level runtime files under `~/.temple/`

If no local adapter is present, Temple still installs its core and hosted launchers cleanly.

## Choose Your Install Style

Temple supports two shell-integration styles.

### Persistent shell

Choose this if you want normal shells to pick up Temple automatically.

Temple will:

- install the dedicated launcher under `~/.temple/bin/`
- install the wrapper under `~/.local/bin/`
- write the documented Temple PATH block into `~/.bashrc`

Use this when you want Temple to feel normally installed.

### Launcher-only

Choose this if you do **not** want Temple to touch shell startup files.

Temple will:

- install the dedicated launcher under `~/.temple/bin/`
- install the wrapper in user space
- leave shell startup files alone

Use this when you want a quieter setup or when you want to call Temple explicitly.

## Hosted Transport Choices

Temple also lets you choose how the installed hosted-provider launchers should transport requests:

- **auto**: Temple uses the available hosted transport path
- **helper**: Temple uses the installed hosted transport helper explicitly
- **native**: Temple prefers a native hosted transport path and fails clearly until it exists

This choice is visible in:

```bash
temple --status
temple --doctor
```

## Hosted Provider Launchers

Temple also installs dedicated hosted-provider launchers in user space:

```bash
temple-openai run gpt-4.1-mini "hello"
temple-xai run grok-3-mini "hello"
temple-anthropic run claude-haiku-4-5-20251001 "hello"
```

If you chose launcher-only mode, or PATH is not picking up the wrappers yet, use the direct paths:

```bash
/home/your-user/.temple/bin/temple-openai run gpt-4.1-mini "hello"
/home/your-user/.temple/bin/temple-xai run grok-3-mini "hello"
/home/your-user/.temple/bin/temple-anthropic run claude-haiku-4-5-20251001 "hello"
```

Hosted provider keys are configured through:

```bash
temple --configure-providers
temple --provider-status
```

## Discovery Choices

Temple does **not** silently inspect adapter-exposed targets unless you choose discovery.

You can choose:

- **Discover and bind**: inspect the current adapter's targets and choose a default
- **Passive install**: no discovery; keep targets explicit
- **Manual default**: type a default target yourself without discovery

If you install Temple before `ollama`, or just want to add it later:

```bash
temple --attach-ollama
```

If you want to switch to another local adapter command later:

```bash
temple --attach-adapter some-adapter
```

## Verify The Install

Check the install state:

```bash
temple --status
```

Run the health check:

```bash
temple --doctor
```

If you chose persistent shell mode, open a new shell or run:

```bash
source ~/.bashrc
```

## Use Temple After Install

If you keep targets explicit:

```bash
ollama run some-target "hello"
```

If you stored a default target:

```bash
ollama run "hello"
```

If you chose launcher-only mode, or plain WSL command mode is skipping your PATH setup:

```bash
/home/your-user/.temple/bin/temple-ollama run some-target "hello"
```

If no local adapter is attached yet, use the hosted launchers first and attach `ollama` later when you want it.

## Useful Support Commands

```bash
temple --status
temple --doctor
temple --list-targets
temple --discover-targets
temple --attach-ollama
temple --attach-adapter some-adapter
temple --persistent-shell
temple --launcher-only
temple --hosted-transport auto
temple --hosted-transport helper
temple --hosted-transport native
temple --uninstall
```

## If Something Feels Off

Start here:

- [TROUBLESHOOTING.md](/home/debbi/projects/temple/TROUBLESHOOTING.md)
- [PRODUCTION.md](/home/debbi/projects/temple/PRODUCTION.md)
