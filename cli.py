#!/usr/bin/env python3
import json
import os
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path


GLOBAL_HOME = Path.home() / ".temple"
CONFIG_PATH = GLOBAL_HOME / "config.json"
RUN_ROOT = GLOBAL_HOME / "runs"
WRAPPER_DIR = Path.home() / ".local" / "bin"
BASHRC_PATH = Path.home() / ".bashrc"
PATH_BLOCK_BEGIN = "# >>> Temple PATH >>>"
PATH_BLOCK_END = "# <<< Temple PATH <<<"
ANSI_RESET = "\033[0m"
FG_BLUE = "94"
FG_YELLOW = "93"
FG_WHITE = "97"
BG_CYAN = "106"


def fail(message: str) -> None:
    raise SystemExit(message)


def detect_upstream_binary() -> str:
    wrapper_path = (WRAPPER_DIR / "ollama").resolve()

    if CONFIG_PATH.exists():
        try:
            config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            candidate = Path(str(config.get("upstream_binary", ""))).resolve()
            if (
                candidate.exists()
                and candidate.is_file()
                and candidate.name == "ollama"
                and os.access(candidate, os.X_OK)
                and candidate != wrapper_path
            ):
                return str(candidate)
        except Exception:
            pass

    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if not entry:
            continue
        entry_path = Path(entry).expanduser().resolve()
        candidate = entry_path / "ollama"
        if not candidate.exists() or not candidate.is_file() or not os.access(candidate, os.X_OK):
            continue
        if candidate.resolve() == wrapper_path:
            continue
        return str(candidate.resolve())

    located = shutil.which("ollama")
    if located:
        candidate = Path(located).resolve()
        if candidate.is_file() and candidate.name == "ollama" and candidate != wrapper_path:
            return str(candidate)

    try:
        shell_located = subprocess.run(
            ["/bin/bash", "-lc", "type -P ollama"],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        ).stdout.strip()
    except Exception:
        shell_located = ""
    if shell_located:
        candidate = Path(shell_located).resolve()
        if candidate.is_file() and candidate.name == "ollama" and candidate != wrapper_path:
            return str(candidate)

    fail("Temple could not find a real `ollama` binary on PATH.")


def list_installed_models(upstream_binary: str) -> list[str]:
    try:
        output = subprocess.run(
            [upstream_binary, "list"],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        ).stdout
    except Exception:
        return []

    lines = [line for line in output.splitlines() if line.strip()]
    if len(lines) < 2:
        return []
    return [line.split()[0] for line in lines[1:] if line.split()]


def load_existing_config() -> dict:
    if not CONFIG_PATH.exists():
        return {}
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def choose_default_model(models: list[str], current_default: str | None) -> str | None:
    if not models:
        return None
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        if current_default in models:
            return current_default
        return models[0]

    print("")
    print("Temple found installed models:")
    for index, model in enumerate(models, start=1):
        marker = " (current)" if model == current_default else ""
        print(f"  {index}. {model}{marker}")

    default_index = models.index(current_default) + 1 if current_default in models else 1
    while True:
        choice = input(f"Choose Temple model [{default_index}]: ").strip()
        if not choice:
            return models[default_index - 1]
        if choice.isdigit():
            number = int(choice)
            if 1 <= number <= len(models):
                return models[number - 1]
        if choice in models:
            return choice
        print("Pick a listed model number or exact model name.")


def ensure_global_config(upstream_binary: str, default_model: str | None, installed_models: list[str]) -> None:
    GLOBAL_HOME.mkdir(parents=True, exist_ok=True)
    RUN_ROOT.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(
        json.dumps(
            {
                "upstream_binary": str(Path(upstream_binary).resolve()),
                "runtime_name": Path(upstream_binary).name,
                "default_model": default_model,
                "installed_models": installed_models,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def ensure_global_wrapper(upstream_binary: str) -> Path:
    install_root = Path(__file__).resolve().parent
    WRAPPER_DIR.mkdir(parents=True, exist_ok=True)
    wrapper_path = WRAPPER_DIR / Path(upstream_binary).name
    wrapper_path.write_text(
        "#!/usr/bin/env sh\n"
        "set -eu\n"
        f'exec python3 "{(install_root / "temple_upstream.py").resolve()}" "$@"\n',
        encoding="utf-8",
    )
    current_mode = wrapper_path.stat().st_mode
    wrapper_path.chmod(current_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return wrapper_path


def ensure_path_block() -> bool:
    block = (
        f"{PATH_BLOCK_BEGIN}\n"
        'if [ -d "$HOME/.local/bin" ] && [[ ":$PATH:" != *":$HOME/.local/bin:"* ]]; then\n'
        '  export PATH="$HOME/.local/bin:$PATH"\n'
        "fi\n"
        f"{PATH_BLOCK_END}\n"
    )

    if BASHRC_PATH.exists():
        current = BASHRC_PATH.read_text(encoding="utf-8")
    else:
        current = ""

    if PATH_BLOCK_BEGIN in current and PATH_BLOCK_END in current:
        return False

    prefix = "" if current.endswith("\n") or not current else "\n"
    BASHRC_PATH.write_text(current + prefix + block, encoding="utf-8")
    return True


def supports_color() -> bool:
    return sys.stdout.isatty() and os.environ.get("TERM", "").lower() != "dumb"


def paint(text: str, fg: str | None = None, bg: str | None = None, enabled: bool = True) -> str:
    if not enabled or not text:
        return text
    codes = []
    if fg:
        codes.append(fg)
    if bg:
        codes.append(bg)
    if not codes:
        return text
    return f"\033[{';'.join(codes)}m{text}{ANSI_RESET}"


def build_logo_lines(color: bool) -> list[str]:
    width = 24
    interior_lines = [
        "",
        "           /\\",
        "          /__\\",
        "    _____/____\\_____",
        "       /   |   \\",
        "      /    |    \\",
        "     o     |     o",
        "    /_\\    |    /_\\",
        "          /",
        "         /",
        "  ===---/---->",
        "       /",
        "      /",
        "     /",
        "",
    ]

    if not color:
        return ["+" + ("-" * width) + "+"] + [f"|{line.ljust(width)}|" for line in interior_lines] + ["+" + ("-" * width) + "+"]

    def border(text: str) -> str:
        return paint(text, fg=FG_BLUE, enabled=True)

    def render_interior(line: str, fg: str | None) -> str:
        padded = line.ljust(width)
        pieces = []
        for char in padded:
            if char == " ":
                pieces.append(paint(" ", bg=BG_CYAN, enabled=True))
            else:
                pieces.append(paint(char, fg=fg, bg=BG_CYAN, enabled=True))
        return "".join(pieces)

    colored_lines = [border("+" + ("-" * width) + "+")]
    for index, line in enumerate(interior_lines):
        if 1 <= index <= 7:
            fg = FG_YELLOW
        elif index == 0 or index == len(interior_lines) - 1:
            fg = None
        else:
            fg = FG_WHITE
        colored_lines.append(border("|") + render_interior(line, fg) + border("|"))
    colored_lines.append(border("+" + ("-" * width) + "+"))
    return colored_lines


def print_banner(upstream_binary: str, wrapper_path: Path, default_model: str | None) -> None:
    color = supports_color()
    for line in build_logo_lines(color):
        print(line)
    if sys.stdout.isatty():
        for frame in ("T", "TE", "TEM", "TEMP", "TEMPL", "TEMPLE"):
            print(f"\r[{frame:<6}]", end="", flush=True)
            time.sleep(0.045)
        print()
    else:
        print("[TEMPLE]")
    print("Background Runtime")
    print("input -> monolith -> validate -> model -> output")
    print("Created by Debbie Peck")
    print('Inspired by Terry Davis, TempleOS, and the "magical" compiler')
    print("")
    print(f"Detected runtime: {upstream_binary}")
    print(f"Temple wrapper:   {wrapper_path}")
    if default_model:
        print(f"Temple model:     {default_model}")
    print("")
    print("Temple is now installed for normal shells.")
    print("Use `ollama` normally in another shell and it will route through Temple.")
    print("Run `temple` again any time to switch the Temple model.")


def main() -> None:
    if len(sys.argv) > 1:
        fail("Temple starts with `temple` and configures the background runtime.")

    upstream_binary = detect_upstream_binary()
    existing = load_existing_config()
    models = list_installed_models(upstream_binary)
    default_model = choose_default_model(models, existing.get("default_model"))
    ensure_global_config(upstream_binary, default_model, models)
    wrapper_path = ensure_global_wrapper(upstream_binary)
    updated_path = ensure_path_block()
    print_banner(upstream_binary, wrapper_path, default_model)
    if updated_path:
        print("")
        print("Temple added ~/.local/bin to ~/.bashrc.")
        print("Open a new shell, or run: source ~/.bashrc")


if __name__ == "__main__":
    main()
