#!/usr/bin/env python3
import json
import os
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Sequence, Tuple


GLOBAL_HOME = Path.home() / ".temple"
CONFIG_PATH = GLOBAL_HOME / "config.json"
RUN_ROOT = GLOBAL_HOME / "runs"
DEFAULT_CONTEXT_LIMIT = 4096
DEFAULT_TIMEOUT_SECONDS = 120
_CONFIG_CACHE: Optional[dict] = None
VALUE_FLAGS = {
    "--dimensions",
    "--format",
    "--keepalive",
    "--think",
    "--width",
    "--height",
    "--steps",
    "--seed",
    "--negative",
}


def fail(message: str) -> None:
    raise SystemExit(message)


def load_config() -> dict:
    global _CONFIG_CACHE
    if _CONFIG_CACHE is not None:
        return _CONFIG_CACHE
    if not CONFIG_PATH.exists():
        fail("Temple is not configured yet. Run `temple` first.")
    try:
        _CONFIG_CACHE = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        fail("Temple config is invalid. Run `temple` again.")
    return _CONFIG_CACHE


def upstream_binary() -> str:
    value = str(load_config().get("upstream_binary", "")).strip()
    if not value:
        fail("Temple is missing the detected runtime path. Run `temple` again.")
    return str(Path(value).resolve())


def engine_binary() -> str:
    value = str(load_config().get("engine_binary", "")).strip()
    if not value:
        fail("Temple is missing the C engine path. Run `temple` again.")
    return str(Path(value).resolve())


def default_model() -> Optional[str]:
    value = str(load_config().get("default_model", "")).strip()
    return value or None


def installed_models() -> list[str]:
    loaded = load_config().get("installed_models", [])
    if not isinstance(loaded, list):
        return []
    return [str(item) for item in loaded if str(item).strip()]


def flag_takes_value(arg: str) -> bool:
    if "=" in arg:
        return False
    return arg in VALUE_FLAGS


def find_run_positionals(tokens: Sequence[str]) -> Tuple[Optional[int], Optional[int]]:
    model_index: Optional[int] = None
    prompt_index: Optional[int] = None
    skip_next = False

    for index, arg in enumerate(tokens):
        if skip_next:
            skip_next = False
            continue
        if arg == "--":
            remainder = list(range(index + 1, len(tokens)))
            if model_index is None and remainder:
                model_index = remainder[0]
            if prompt_index is None and len(remainder) > 1:
                prompt_index = remainder[1]
            break
        if arg.startswith("-"):
            if flag_takes_value(arg):
                skip_next = True
            continue
        if model_index is None:
            model_index = index
            continue
        if prompt_index is None:
            prompt_index = index
            break

    return model_index, prompt_index


def resolve_run_targets(tokens: Sequence[str]) -> Tuple[Optional[str], Optional[int], Optional[int]]:
    first_pos, second_pos = find_run_positionals(tokens)
    selected_default = default_model()
    known_models = set(installed_models())

    if first_pos is None:
        return selected_default, None, None

    candidate = tokens[first_pos]

    if second_pos is not None:
        return candidate, first_pos, second_pos

    if candidate in known_models:
        return candidate, first_pos, None

    if selected_default:
        return selected_default, None, first_pos

    return candidate, first_pos, None


def build_monolith_with_engine(prompt_text: str, model: str) -> Tuple[str, str]:
    completed = subprocess.run(
        [engine_binary(), "runtime", "--model", model],
        input=prompt_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if completed.returncode != 0:
        message = completed.stderr.strip() or completed.stdout.strip() or "C engine failed"
        raise RuntimeError(message)
    monolith = completed.stdout
    if not monolith.strip():
        raise RuntimeError("C engine produced an empty monolith")
    return monolith, "ok (c-engine)"


def snapshots_enabled() -> bool:
    value = str(os.environ.get("TEMPLE_ENABLE_SNAPSHOTS", "")).strip().lower()
    return value in {"1", "true", "yes", "on"}


def write_run_snapshot(argv: Sequence[str], prompt_text: str, monolith: str, output_text: str, validation: str) -> None:
    if not snapshots_enabled():
        return
    RUN_ROOT.mkdir(parents=True, exist_ok=True)
    run_dir = (RUN_ROOT / datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")).resolve()
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "request.txt").write_text(prompt_text + "\n", encoding="utf-8")
    (run_dir / "monolith.txt").write_text(monolith, encoding="utf-8")
    (run_dir / "output.txt").write_text(output_text, encoding="utf-8")
    (run_dir / "result.json").write_text(
        json.dumps(
            {
                "argv": list(argv),
                "validation": validation,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def run_upstream(args: Sequence[str], stdin_data: Optional[str] = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [upstream_binary(), *args],
        input=stdin_data,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def env_int(name: str, default: int) -> int:
    raw = str(os.environ.get(name, "")).strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def ollama_host() -> str:
    host = str(os.environ.get("OLLAMA_HOST", "127.0.0.1:11434")).strip()
    if host.startswith("http://") or host.startswith("https://"):
        return host.rstrip("/")
    return f"http://{host.rstrip('/')}"


def call_ollama_api(model: str, prompt: str, context_limit: int, timeout_seconds: int) -> str:
    payload = json.dumps(
        {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": 0,
                "num_ctx": context_limit,
            },
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        f"{ollama_host()}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
        data = json.load(response)
    return str(data.get("response", ""))


def execute_one_shot(
    original_args: Sequence[str],
    model: str,
    prompt_text: str,
    model_index: Optional[int],
    prompt_index: Optional[int],
) -> int:
    try:
        monolith, validation = build_monolith_with_engine(prompt_text, model)
    except Exception as exc:
        error_text = f"Temple C engine failed: {exc}\n"
        sys.stderr.write(error_text)
        write_run_snapshot(sys.argv[1:], prompt_text, "", error_text, f"failed: {exc}")
        return 1

    try:
        output = call_ollama_api(
            model,
            monolith,
            context_limit=env_int("TEMPLE_CONTEXT_LIMIT", DEFAULT_CONTEXT_LIMIT),
            timeout_seconds=env_int("TEMPLE_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS),
        )
    except Exception as exc:
        error_text = f"Temple upstream request failed: {exc}\n"
        sys.stderr.write(error_text)
        write_run_snapshot(sys.argv[1:], prompt_text, monolith, error_text, validation)
        return 1

    sys.stdout.write(output)
    if output and not output.endswith("\n"):
        sys.stdout.write("\n")
    write_run_snapshot(sys.argv[1:], prompt_text, monolith, output, validation)
    return 0


def main() -> None:
    if len(sys.argv) < 2:
        os.execv(upstream_binary(), [upstream_binary()])

    if sys.argv[1] != "run":
        os.execv(upstream_binary(), [upstream_binary(), *sys.argv[1:]])

    run_tokens = sys.argv[2:]
    selected_model, model_index, prompt_index = resolve_run_targets(run_tokens)

    if not selected_model:
        fail("Temple has no active model. Run `temple` first and choose one.")

    prompt_text: Optional[str] = None
    if prompt_index is not None:
        prompt_text = run_tokens[prompt_index]
    elif not sys.stdin.isatty():
        prompt_text = sys.stdin.read().strip()

    if prompt_text:
        raise SystemExit(execute_one_shot(sys.argv[1:], selected_model, prompt_text, model_index, prompt_index))

    forward_tokens = list(run_tokens)
    if model_index is None:
        first_pos, _ = find_run_positionals(forward_tokens)
        insert_model_at = first_pos if first_pos is not None else len(forward_tokens)
        forward_tokens.insert(insert_model_at, selected_model)
    os.execv(upstream_binary(), [upstream_binary(), "run", *forward_tokens])


if __name__ == "__main__":
    main()
