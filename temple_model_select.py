#!/usr/bin/env python3
import json
import os
import sys
from pathlib import Path


def load_models() -> list[str]:
    raw = os.environ.get("TEMPLE_MODEL_LIST", "[]")
    try:
        loaded = json.loads(raw)
    except json.JSONDecodeError:
        return []
    if not isinstance(loaded, list):
        return []
    return [str(item) for item in loaded if str(item).strip()]


def write_default_model(selected: str) -> None:
    config_path = os.environ.get("TEMPLE_CONFIG_PATH", "").strip()
    if not config_path:
        return
    path = Path(config_path)
    if not path.exists():
        return
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return
    config["default_model"] = selected
    path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    models = load_models()
    if not models:
        print("No installed models were found for this Temple session.", file=sys.stderr)
        return 1

    current = os.environ.get("TEMPLE_DEFAULT_MODEL", "").strip()
    current_index = models.index(current) + 1 if current in models else 1

    print("Temple models:")
    for index, model in enumerate(models, start=1):
        marker = " (current)" if model == current else ""
        print(f"  {index}. {model}{marker}")

    while True:
        choice = input(f"Choose Temple model [{current_index}]: ").strip()
        if not choice:
            selected = models[current_index - 1]
            break
        if choice.isdigit():
            number = int(choice)
            if 1 <= number <= len(models):
                selected = models[number - 1]
                break
        if choice in models:
            selected = choice
            break
        print("Pick a listed model number or exact model name.")

    write_default_model(selected)
    print(selected, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
