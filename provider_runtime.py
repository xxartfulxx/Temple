#!/usr/bin/env python3
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


PROVIDER_CONFIG = {
    "openai": {
        "label": "OpenAI",
        "key_envs": ("TEMPLE_OPENAI_API_KEY", "OPENAI_API_KEY"),
        "base_url_envs": ("TEMPLE_OPENAI_BASE_URL", "OPENAI_BASE_URL"),
        "default_base_url": "https://api.openai.com/v1/chat/completions",
        "kind": "openai-compatible",
    },
    "xai": {
        "label": "xAI",
        "key_envs": ("TEMPLE_XAI_API_KEY", "XAI_API_KEY"),
        "base_url_envs": ("TEMPLE_XAI_BASE_URL", "XAI_BASE_URL"),
        "default_base_url": "https://api.x.ai/v1/chat/completions",
        "kind": "openai-compatible",
    },
    "anthropic": {
        "label": "Anthropic",
        "key_envs": ("TEMPLE_ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY"),
        "base_url_envs": ("TEMPLE_ANTHROPIC_BASE_URL", "ANTHROPIC_BASE_URL"),
        "default_base_url": "https://api.anthropic.com/v1/messages",
        "kind": "anthropic",
    },
}


def read_text(path: str | None) -> str:
    if path:
        return Path(path).read_text(encoding="utf-8")
    return sys.stdin.read()


def resolve_env(names: tuple[str, ...], default: str = "") -> str:
    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return default


def extract_openai_response_text(data: dict[str, object]) -> str:
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        return ""
    first = choices[0]
    if not isinstance(first, dict):
        return ""
    message = first.get("message")
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""

    collected: list[str] = []
    for block in content:
        if isinstance(block, dict) and isinstance(block.get("text"), str):
            collected.append(block["text"])
    return "".join(collected)


def extract_anthropic_response_text(data: dict[str, object]) -> str:
    content = data.get("content")
    if not isinstance(content, list):
        return ""

    collected: list[str] = []
    for block in content:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text" and isinstance(block.get("text"), str):
            collected.append(block["text"])
    return "".join(collected)


def post_json(url: str, payload: dict[str, object], headers: dict[str, str], timeout_seconds: int, provider_label: str) -> dict[str, object]:
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", **headers},
    )

    last_error: str | None = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
                data = json.load(response)
            if isinstance(data, dict):
                return data
            raise SystemExit(f"{provider_label} request failed: response was not a JSON object")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            last_error = f"{provider_label} request failed with HTTP {exc.code}: {detail}"
            if exc.code in {429, 500, 502, 503, 504} and attempt < 2:
                time.sleep(1.0 + attempt)
                continue
            raise SystemExit(last_error) from exc
        except urllib.error.URLError as exc:
            last_error = f"{provider_label} request failed: {exc}"
            if attempt < 2:
                time.sleep(1.0 + attempt)
                continue
            raise SystemExit(last_error) from exc

    raise SystemExit(last_error or f"{provider_label} request failed")


def call_provider(backend: str, model: str, prompt: str, timeout_seconds: int) -> str:
    config = PROVIDER_CONFIG[backend]
    label = str(config["label"])
    api_key = resolve_env(tuple(config["key_envs"]))  # type: ignore[arg-type]
    if not api_key:
        raise SystemExit(f"{label} key is not configured. Run `temple --configure-providers`.")

    base_url = resolve_env(tuple(config["base_url_envs"]), str(config["default_base_url"]))  # type: ignore[arg-type]
    if str(config["kind"]) == "openai-compatible":
        data = post_json(
            base_url,
            {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0,
            },
            {"Authorization": f"Bearer {api_key}"},
            timeout_seconds,
            label,
        )
        text = extract_openai_response_text(data)
    else:
        data = post_json(
            base_url,
            {
                "model": model,
                "max_tokens": 64,
                "temperature": 0,
                "messages": [{"role": "user", "content": prompt}],
            },
            {
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
            },
            timeout_seconds,
            label,
        )
        text = extract_anthropic_response_text(data)

    if text.strip():
        return text

    error = data.get("error")
    if isinstance(error, dict) and isinstance(error.get("message"), str):
        raise SystemExit(f"{label} request failed: {error['message']}")
    raise SystemExit(f"{label} request failed: response did not contain output text")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="temple-provider-runtime")
    parser.add_argument("--backend", required=True, choices=tuple(PROVIDER_CONFIG))
    parser.add_argument("--model", required=True)
    parser.add_argument("--prompt-file")
    parser.add_argument("--timeout-seconds", type=int, default=120)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    prompt = read_text(args.prompt_file)
    response = call_provider(args.backend, args.model, prompt, args.timeout_seconds)
    sys.stdout.write(response)


if __name__ == "__main__":
    main()
