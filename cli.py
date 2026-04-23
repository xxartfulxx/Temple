#!/usr/bin/env python3
import argparse
import getpass
import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path


GLOBAL_HOME = Path.home() / ".temple"
CONFIG_PATH = GLOBAL_HOME / "config.json"
RUN_ROOT = GLOBAL_HOME / "runs"
ENGINE_DIR = GLOBAL_HOME / "bin"
WRAPPER_DIR = Path.home() / ".local" / "bin"
BASHRC_PATH = Path.home() / ".bashrc"
ENGINE_SOURCE = Path(__file__).resolve().parent / "src" / "temple.c"
MODELS_PATH = GLOBAL_HOME / "installed_models.txt"
RUNTIME_ENV_PATH = GLOBAL_HOME / "runtime.env"
PROVIDER_KEYS_PATH = GLOBAL_HOME / "provider_keys.json"
PROVIDER_ENV_PATH = GLOBAL_HOME / "provider_keys.env"
PATH_BLOCK_BEGIN = "# >>> Temple PATH >>>"
PATH_BLOCK_END = "# <<< Temple PATH <<<"
ANSI_RESET = "\033[0m"
FG_BLUE = "94"
FG_CYAN = "96"
FG_YELLOW = "93"
FG_WHITE = "97"
SUPPORTED_PROVIDERS = {
    "openai": {
        "label": "OpenAI",
        "env": "OPENAI_API_KEY",
    },
    "xai": {
        "label": "xAI",
        "env": "XAI_API_KEY",
    },
    "anthropic": {
        "label": "Anthropic",
        "env": "ANTHROPIC_API_KEY",
    },
}
PROVIDER_HELPER_SOURCE = Path(__file__).resolve().parent / "provider_runtime.py"
PROVIDER_DEFAULT_BASE_URLS = {
    "openai": "https://api.openai.com/v1/chat/completions",
    "xai": "https://api.x.ai/v1/chat/completions",
    "anthropic": "https://api.anthropic.com/v1/messages",
}


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="temple",
        description="Install and configure the Temple runtime so your backend calls can pass through Temple first.",
    )
    parser.add_argument(
        "--discover-targets",
        action="store_true",
        help="Ask Temple to inspect the targets exposed by the current backend adapter and let you choose a default one.",
    )
    parser.add_argument(
        "--skip-discovery",
        "--install-only",
        dest="skip_discovery",
        action="store_true",
        help="Install Temple without inspecting the targets exposed by the current backend adapter.",
    )
    parser.add_argument(
        "--default-target",
        "--default-model",
        dest="default_target",
        help="Set a default backend target yourself without asking Temple to inspect adapter-exposed targets.",
    )
    parser.add_argument(
        "--clear-default",
        action="store_true",
        help="Clear the stored default target so Temple only works with explicit target names.",
    )
    parser.add_argument(
        "--list-targets",
        action="store_true",
        help="Show which targets the current backend adapter exposes right now, then exit.",
    )
    parser.add_argument(
        "--attach-ollama",
        action="store_true",
        help="Attach the local ollama adapter to an existing Temple core install when ollama is available.",
    )
    parser.add_argument(
        "--attach-adapter",
        help="Attach or switch to a local adapter command by name or absolute path.",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Use the safe non-interactive path when no setup mode is given.",
    )
    parser.add_argument(
        "--persistent-shell",
        action="store_true",
        help="Persist Temple into normal shells by writing the documented PATH block.",
    )
    parser.add_argument(
        "--launcher-only",
        action="store_true",
        help="Install Temple without changing shell startup files; use the launcher directly.",
    )
    parser.add_argument(
        "--hosted-transport",
        choices=("auto", "helper", "native"),
        help="Choose how installed hosted-provider launchers should transport requests.",
    )
    parser.add_argument(
        "--configure-providers",
        action="store_true",
        help="Configure hosted API provider keys in Temple's user-level config store.",
    )
    parser.add_argument(
        "--provider-status",
        action="store_true",
        help="Show which hosted API providers currently have keys configured in Temple.",
    )
    parser.add_argument(
        "--set-provider-key",
        choices=tuple(SUPPORTED_PROVIDERS),
        help="Set one hosted provider key in Temple's user-level config store.",
    )
    parser.add_argument(
        "--clear-provider-key",
        choices=tuple(SUPPORTED_PROVIDERS),
        help="Remove one hosted provider key from Temple's user-level config store.",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Show the current Temple install state, active paths, and configured providers.",
    )
    parser.add_argument(
        "--doctor",
        action="store_true",
        help="Run a Temple health check and report any install/runtime problems clearly.",
    )
    parser.add_argument(
        "--uninstall",
        action="store_true",
        help="Remove the Temple install from user space and restore shell state.",
    )
    return parser


def fail(message: str) -> None:
    raise SystemExit(message)


def load_provider_keys() -> dict[str, str]:
    if not PROVIDER_KEYS_PATH.exists():
        return {}
    try:
        data = json.loads(PROVIDER_KEYS_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    if not isinstance(data, dict):
        return {}

    cleaned: dict[str, str] = {}
    for provider in SUPPORTED_PROVIDERS:
        value = data.get(provider)
        if isinstance(value, str) and value.strip():
            cleaned[provider] = value.strip()
    return cleaned


def write_provider_env(keys: dict[str, str]) -> None:
    GLOBAL_HOME.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    for provider in SUPPORTED_PROVIDERS:
        value = keys.get(provider, "").strip()
        if value:
            lines.append(f"{provider_key_env_name(provider)}={shlex.quote(value)}")

    if lines:
        PROVIDER_ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
        PROVIDER_ENV_PATH.chmod(stat.S_IRUSR | stat.S_IWUSR)
    elif PROVIDER_ENV_PATH.exists():
        PROVIDER_ENV_PATH.unlink()


def save_provider_keys(keys: dict[str, str]) -> None:
    GLOBAL_HOME.mkdir(parents=True, exist_ok=True)
    payload = {provider: keys[provider] for provider in SUPPORTED_PROVIDERS if keys.get(provider)}
    PROVIDER_KEYS_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    PROVIDER_KEYS_PATH.chmod(stat.S_IRUSR | stat.S_IWUSR)
    write_provider_env(payload)


def provider_label(provider: str) -> str:
    return str(SUPPORTED_PROVIDERS[provider]["label"])


def provider_env_name(provider: str) -> str:
    return str(SUPPORTED_PROVIDERS[provider]["env"])


def provider_runtime_name(provider: str) -> str:
    return f"temple-{provider}"


def provider_key_env_name(provider: str) -> str:
    return f"TEMPLE_{provider.upper()}_API_KEY"


def provider_base_url_env_name(provider: str) -> str:
    return f"TEMPLE_{provider.upper()}_BASE_URL"


def provider_wrapper_path(provider: str) -> Path:
    return (WRAPPER_DIR / provider_runtime_name(provider)).resolve()


def provider_launcher_path(provider: str) -> Path:
    return (ENGINE_DIR / provider_runtime_name(provider)).resolve()


def provider_helper_install_path() -> Path:
    return (ENGINE_DIR / "temple_provider_runtime.py").resolve()


def masked_secret(secret: str) -> str:
    if len(secret) <= 10:
        return "*" * len(secret)
    return f"{secret[:6]}...{secret[-4:]}"


def print_provider_status(keys: dict[str, str]) -> None:
    print("Temple hosted provider status:")
    for provider in SUPPORTED_PROVIDERS:
        label = provider_label(provider)
        env_name = provider_env_name(provider)
        if provider in keys:
            print(f"  - {label}: configured ({masked_secret(keys[provider])})")
        else:
            print(f"  - {label}: not configured")
        print(f"      env override: {env_name}")


def prompt_yes_no(message: str, default: bool = False) -> bool:
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        return default
    suffix = "[Y/n]" if default else "[y/N]"
    while True:
        answer = input(f"{message} {suffix} ").strip().lower()
        if not answer:
            return default
        if answer in {"y", "yes"}:
            return True
        if answer in {"n", "no"}:
            return False
        print("Please answer yes or no.")


def prompt_provider_key(provider: str) -> str | None:
    env_name = provider_env_name(provider)
    label = provider_label(provider)
    env_value = os.environ.get(env_name, "").strip()

    if env_value:
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            return env_value
        if prompt_yes_no(f"Use the {label} key from {env_name} for this setup?", default=True):
            return env_value

    if not sys.stdin.isatty() or not sys.stdout.isatty():
        fail(
            f"{label} key setup needs either an interactive shell or the {env_name} environment variable."
        )

    print(f"Enter the {label} API key. Input is hidden.")
    print("Leave it blank to skip.")
    while True:
        first = getpass.getpass(f"{label} API key: ").strip()
        if not first:
            return None
        confirm = getpass.getpass(f"Re-enter {label} API key: ").strip()
        if first == confirm:
            return first
        print("Keys did not match. Try again.")


def set_provider_key(provider: str, key_value: str) -> None:
    keys = load_provider_keys()
    keys[provider] = key_value.strip()
    save_provider_keys(keys)


def clear_provider_key(provider: str) -> bool:
    keys = load_provider_keys()
    if provider not in keys:
        return False
    keys.pop(provider, None)
    save_provider_keys(keys)
    return True


def configure_single_provider(provider: str) -> None:
    label = provider_label(provider)
    key_value = prompt_provider_key(provider)
    if not key_value:
        print(f"{label} key unchanged.")
        return
    set_provider_key(provider, key_value)
    print(f"{label} key stored in Temple's user-level config.")


def configure_providers_interactive() -> None:
    keys = load_provider_keys()
    print("")
    print("Temple hosted provider setup")
    print("Keys are stored in Temple's user-level config under ~/.temple/.")
    print("They are not stored in the repo.")
    print("")
    print_provider_status(keys)
    print("")
    for provider in SUPPORTED_PROVIDERS:
        label = provider_label(provider)
        current_state = "configured" if provider in keys else "not configured"
        print(f"{label}: {current_state}")
        while True:
            choice = input("Choose [k]eep, [s]et, [c]lear: ").strip().lower()
            if not choice or choice == "k":
                break
            if choice == "s":
                key_value = prompt_provider_key(provider)
                if key_value:
                    keys[provider] = key_value
                    print(f"{label} key stored.")
                else:
                    print(f"{label} key unchanged.")
                break
            if choice == "c":
                if provider in keys:
                    keys.pop(provider, None)
                    print(f"{label} key cleared.")
                else:
                    print(f"{label} was not configured.")
                break
            print("Choose k, s, or c.")

    save_provider_keys(keys)
    print("")
    print_provider_status(keys)


def find_upstream_binary() -> str | None:
    if CONFIG_PATH.exists():
        try:
            config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            stored = str(config.get("upstream_binary", "")).strip()
            if stored:
                candidate = Path(stored).resolve()
                wrapper_path = wrapper_path_for_runtime(candidate.name)
                if candidate.exists() and candidate.is_file() and os.access(candidate, os.X_OK) and candidate != wrapper_path:
                    return str(candidate)
        except Exception:
            pass

    return resolve_adapter_binary("ollama")


def resolve_adapter_binary(adapter: str) -> str | None:
    raw = adapter.strip()
    if not raw:
        return None

    candidate_path = Path(raw).expanduser()
    if candidate_path.is_absolute() or "/" in raw:
        resolved = candidate_path.resolve()
        wrapper_path = wrapper_path_for_runtime(resolved.name)
        if resolved.exists() and resolved.is_file() and os.access(resolved, os.X_OK) and resolved != wrapper_path:
            return str(resolved)
        return None

    wrapper_path = wrapper_path_for_runtime(raw)

    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if not entry:
            continue
        entry_path = Path(entry).expanduser().resolve()
        candidate = entry_path / raw
        if not candidate.exists() or not candidate.is_file() or not os.access(candidate, os.X_OK):
            continue
        if candidate.resolve() == wrapper_path:
            continue
        return str(candidate.resolve())

    located = shutil.which(raw)
    if located:
        candidate = Path(located).resolve()
        if candidate.is_file() and candidate.name == raw and candidate != wrapper_path:
            return str(candidate)

    try:
        shell_located = subprocess.run(
            ["/bin/bash", "-lc", f"type -P {shlex.quote(raw)}"],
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
        if candidate.is_file() and candidate.name == raw and candidate != wrapper_path:
            return str(candidate)

    return None


def detect_upstream_binary() -> str:
    upstream_binary = find_upstream_binary()
    if upstream_binary:
        return upstream_binary
    fail("Temple could not find a real `ollama` binary on PATH.")


def resolve_requested_adapter(args: argparse.Namespace) -> str | None:
    if args.attach_ollama and args.attach_adapter:
        fail("Choose either --attach-ollama or --attach-adapter, not both.")
    if args.attach_ollama:
        adapter = resolve_adapter_binary("ollama")
        if adapter:
            return adapter
        fail("Temple could not find a real `ollama` binary on PATH to attach.")
    if args.attach_adapter:
        adapter = resolve_adapter_binary(args.attach_adapter)
        if adapter:
            return adapter
        fail(f"Temple could not find a real `{args.attach_adapter}` adapter on PATH or at that path.")
    return None


def detect_c_compiler() -> str:
    for candidate in ("cc", "gcc", "clang"):
        located = shutil.which(candidate)
        if located:
            return str(Path(located).resolve())
    fail("Temple could not find a system C compiler (`cc`, `gcc`, or `clang`).")


def adapter_target_list_command(upstream_binary: str) -> str:
    return f"{Path(upstream_binary).resolve()} list"


def adapter_request_base() -> str:
    host_value = os.environ.get("OLLAMA_HOST", "127.0.0.1:11434").strip() or "127.0.0.1:11434"
    if host_value.startswith("http://") or host_value.startswith("https://"):
        return host_value.rstrip("/")
    return f"http://{host_value.rstrip('/')}"


def adapter_request_endpoint() -> str:
    return f"{adapter_request_base()}/api/generate"


def build_engine_binary(compiler: str) -> Path:
    ENGINE_DIR.mkdir(parents=True, exist_ok=True)
    engine_binary = (ENGINE_DIR / "temple_engine").resolve()
    completed = subprocess.run(
        [
            compiler,
            "-O2",
            "-std=c99",
            "-Wall",
            "-Wextra",
            "-pedantic",
            str(ENGINE_SOURCE.resolve()),
            "-o",
            str(engine_binary),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if completed.returncode != 0:
        message = completed.stderr.strip() or completed.stdout.strip() or "unknown compiler failure"
        fail(f"Temple could not build the C engine:\n{message}")
    current_mode = engine_binary.stat().st_mode
    engine_binary.chmod(current_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return engine_binary


def launcher_path_for(upstream_binary: str) -> Path:
    return (ENGINE_DIR / f"temple-{Path(upstream_binary).name}").resolve()


def ensure_provider_runtime_helper() -> Path:
    ENGINE_DIR.mkdir(parents=True, exist_ok=True)
    helper_path = provider_helper_install_path()
    shutil.copyfile(PROVIDER_HELPER_SOURCE, helper_path)
    current_mode = helper_path.stat().st_mode
    helper_path.chmod(current_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return helper_path


def list_adapter_targets(upstream_binary: str) -> list[str]:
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
    print("Step 3 of 3 - Choose a default target")
    print("Temple found these targets from the current adapter:")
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


def print_welcome_header() -> None:
    if sys.stdin.isatty() and sys.stdout.isatty():
        sys.stdout.write("\033[H\033[2J")
        sys.stdout.flush()
    if supports_color():
        print("\033[34m╔══════════════════════════════════════════════════════╗\033[0m")
        print("\033[34m║                                                      ║\033[0m")
        print("\033[34m║\033[1;36m                        TEMPLE                        \033[34m║\033[0m")
        print("\033[34m║                                                      ║\033[0m")
        print("\033[34m║\033[37m             Structure-first C runtime layer          \033[34m║\033[0m")
        print("\033[34m║                                                      ║\033[0m")
        print("\033[34m╚══════════════════════════════════════════════════════╝\033[0m")
    else:
        print("╔══════════════════════════════════════════════════════╗")
        print("║                                                      ║")
        print("║                        TEMPLE                        ║")
        print("║                                                      ║")
        print("║             Structure-first C runtime layer          ║")
        print("║                                                      ║")
        print("╚══════════════════════════════════════════════════════╝")
    print("Built by Debbie Peck.")
    print('Inspired by Terry Davis, TempleOS, and the "motorcycle" compiler idea.')


def has_install_management_request(args: argparse.Namespace) -> bool:
    return any(
        (
            args.discover_targets,
            args.skip_discovery,
            bool(args.default_target),
            args.clear_default,
            args.list_targets,
            args.attach_ollama,
            bool(args.attach_adapter),
            args.yes,
            args.persistent_shell,
            args.launcher_only,
            bool(args.hosted_transport),
        )
    )


def print_setup_overview(upstream_binary: str, current_default: str | None) -> None:
    print_welcome_header()
    print("Temple setup")
    print("Temple is a structured-first C runtime layer.")
    print("It sits between your command and the backend so requests pass through Temple first.")
    print("It can keep targets explicit, or store a default for shorter calls.")
    print("Temple only inspects adapter-exposed targets if you choose discovery.")
    print(f"Detected local adapter: {upstream_binary if upstream_binary else 'none'}")
    if current_default:
        print(f"Current default target: {current_default}")
    else:
        print("Current default target: none")
    print("")
    print("Step 1 of 3 - Pick a setup style")
    print("1. Discover and bind  - inspect adapter targets and choose a default")
    print("2. Passive install    - no discovery; keep target names explicit")
    print("3. Manual default     - type the default target yourself")
    print("4. Quit")
    print("")
    print("Quick help: temple --help")


def print_installed_overview(config: dict) -> None:
    runtime_name = runtime_name_from_config(config)
    wrapper_path = wrapper_path_for_runtime(runtime_name)
    launcher_path = Path(str(config.get("launcher_path", launcher_path_for(runtime_name))))
    print_welcome_header()
    print("Temple is already installed.")
    if config.get("upstream_binary"):
        print("Use `ollama ...` for normal runtime calls through Temple.")
    else:
        print("Temple core is installed without a local adapter bound yet.")
    default_target = config.get("default_model")
    shell_integration = shell_integration_mode_from_config(config)
    hosted_transport = hosted_transport_mode_from_config(config)
    print(f"Detected local adapter: {config.get('upstream_binary', 'none') or 'none'}")
    print(f"Current default target: {default_target if default_target else 'none'}")
    print(f"Shell integration: {shell_integration}")
    print(f"Hosted transport: {hosted_transport}")
    print("")
    print("Next steps:")
    if config.get("upstream_binary"):
        if default_target:
            print(f"  ollama run \"hello\"                  use the stored default target ({default_target})")
        else:
            print("  ollama run some-target \"hello\"      use an explicit target")
    print("  temple --status                      inspect the current install")
    print("  temple --doctor                      run a health check")
    print("  temple --provider-status             see hosted provider setup")
    print("")
    print("Manage Temple:")
    print("  temple --status            inspect the current install")
    print("  temple --doctor            run a health check")
    print("  temple --attach-ollama     attach the local ollama adapter when it is available")
    print("  temple --attach-adapter X  attach or switch to a local adapter command")
    print("  temple --discover-targets  choose a default from adapter-exposed targets")
    print("  temple --default-target X  set a default target manually")
    print("  temple --configure-providers")
    print("  temple --hosted-transport helper")
    print("  temple --uninstall")


def prompt_setup_mode(upstream_binary: str | None, current_default: str | None) -> str:
    print_setup_overview(upstream_binary, current_default)
    print("")
    while True:
        choice = input("Choose setup mode [1]: ").strip().lower()
        if not choice or choice == "1":
            return "discover"
        if choice == "2":
            return "passive"
        if choice == "3":
            return "manual"
        if choice == "4" or choice in {"q", "quit", "exit"}:
            return "quit"
        print("Choose 1, 2, 3, or 4.")


def prompt_manual_default(current_default: str | None) -> str | None:
    print("")
    print("Manual default target setup")
    print("Temple will not inspect adapter-exposed targets in this mode.")
    if current_default:
        print(f"Current default target: {current_default}")
    print("Leave blank to keep the current value.")
    print("Type `none` to clear the default target.")
    while True:
        entered = input("Default target: ").strip()
        if not entered:
            return current_default
        if entered.lower() in {"none", "clear"}:
            return None
        return entered


def shell_integration_mode_from_config(config: dict | None) -> str:
    if not config:
        return "persistent"
    value = str(config.get("shell_integration", "persistent")).strip()
    if value in {"persistent", "launcher-only"}:
        return value
    return "persistent"


def hosted_transport_mode_from_config(config: dict | None) -> str:
    if not config:
        return "auto"
    value = str(config.get("hosted_transport", "auto")).strip()
    if value in {"auto", "helper", "native"}:
        return value
    return "auto"


def prompt_shell_integration_mode(current_mode: str) -> str:
    print("")
    print("Step 2 of 3 - Shell integration")
    print("Choose whether Temple should appear in normal shells or stay launcher-only.")
    print("1. Persistent shell integration  - Temple updates ~/.bashrc so normal shells pick it up")
    print("2. Launcher-only                 - Temple does not change shell startup files")
    default_choice = "1" if current_mode != "launcher-only" else "2"
    while True:
        choice = input(f"Choose shell integration [{default_choice}]: ").strip().lower()
        if not choice:
            choice = default_choice
        if choice == "1":
            return "persistent"
        if choice == "2":
            return "launcher-only"
        print("Choose 1 or 2.")


def resolve_shell_integration_mode(args: argparse.Namespace, existing_config: dict) -> str:
    if args.persistent_shell and args.launcher_only:
        fail("Choose either --persistent-shell or --launcher-only, not both.")
    if args.persistent_shell:
        return "persistent"
    if args.launcher_only:
        return "launcher-only"
    current_mode = shell_integration_mode_from_config(existing_config)
    if not sys.stdin.isatty() or not sys.stdout.isatty() or args.yes:
        return current_mode
    return prompt_shell_integration_mode(current_mode)


def prompt_hosted_transport_mode(current_mode: str) -> str:
    print("")
    print("Step 3 of 3 - Hosted transport")
    print("Choose how Temple should run hosted provider launchers on this machine.")
    print("1. Auto    - let Temple choose the available hosted transport path")
    print("2. Helper  - use the installed hosted transport helper explicitly")
    print("3. Native  - prefer a native hosted transport path when available")
    defaults = {"auto": "1", "helper": "2", "native": "3"}
    default_choice = defaults.get(current_mode, "1")
    while True:
        choice = input(f"Choose hosted transport [{default_choice}]: ").strip().lower()
        if not choice:
            choice = default_choice
        if choice == "1":
            return "auto"
        if choice == "2":
            return "helper"
        if choice == "3":
            return "native"
        print("Choose 1, 2, or 3.")


def resolve_hosted_transport_mode(args: argparse.Namespace, existing_config: dict) -> str:
    if args.hosted_transport:
        return args.hosted_transport
    current_mode = hosted_transport_mode_from_config(existing_config)
    if not sys.stdin.isatty() or not sys.stdout.isatty() or args.yes:
        return current_mode
    return prompt_hosted_transport_mode(current_mode)


def resolve_setup_mode(
    args: argparse.Namespace,
    upstream_binary: str | None,
    current_default: str | None,
) -> str:
    explicit_mode_count = sum(
        1
        for enabled in (
            args.discover_targets,
            args.skip_discovery,
            bool(args.default_target),
            args.clear_default,
            args.attach_ollama,
            bool(args.attach_adapter),
        )
        if enabled
    )
    if explicit_mode_count > 1:
        fail("Choose one setup mode at a time.")

    if args.list_targets:
        return "list"
    if args.attach_ollama or args.attach_adapter:
        return "attach"
    if args.discover_targets:
        return "discover"
    if args.skip_discovery:
        return "passive"
    if args.default_target or args.clear_default:
        return "manual"
    if not sys.stdin.isatty() or not sys.stdout.isatty() or args.yes:
        return "passive"
    return prompt_setup_mode(upstream_binary, current_default)


def print_targets(models: list[str]) -> None:
    if not models:
        print("Temple did not find any targets from the current adapter.")
        return
    print("Temple can currently see these targets from the current adapter:")
    for model in models:
        print(f"  - {model}")


def runtime_name_from_config(config: dict | None) -> str:
    if not config:
        return "ollama"
    value = str(config.get("runtime_name", "ollama")).strip()
    return value or "ollama"


def wrapper_path_for_runtime(runtime_name: str) -> Path:
    return (WRAPPER_DIR / runtime_name).resolve()


def read_runtime_env_lines() -> list[str]:
    if not RUNTIME_ENV_PATH.exists():
        return []
    return [line.rstrip("\n") for line in RUNTIME_ENV_PATH.read_text(encoding="utf-8").splitlines()]


def path_prefers_wrapper(wrapper_path: Path) -> bool:
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if not entry:
            continue
        candidate = (Path(entry).expanduser().resolve() / wrapper_path.name).resolve()
        if candidate.exists():
            return candidate == wrapper_path
    return False


def remove_path_block() -> bool:
    if not BASHRC_PATH.exists():
        return False
    current = BASHRC_PATH.read_text(encoding="utf-8")
    start = current.find(PATH_BLOCK_BEGIN)
    end = current.find(PATH_BLOCK_END)
    if start == -1 or end == -1 or end < start:
        return False
    end += len(PATH_BLOCK_END)
    while end < len(current) and current[end] in "\r\n":
        end += 1
    updated = current[:start].rstrip("\n")
    tail = current[end:].lstrip("\n")
    if updated and tail:
        updated = updated + "\n\n" + tail
    elif tail:
        updated = tail
    else:
        updated = updated + ("\n" if updated else "")
    BASHRC_PATH.write_text(updated, encoding="utf-8")
    return True


def print_temple_status() -> None:
    config = load_existing_config()
    runtime_name = runtime_name_from_config(config)
    wrapper_path = wrapper_path_for_runtime(runtime_name)
    launcher_path = Path(str(config.get("launcher_path", launcher_path_for(runtime_name)))) if config else launcher_path_for(runtime_name)
    engine_path = Path(str(config.get("engine_binary", ENGINE_DIR / "temple_engine"))) if config else ENGINE_DIR / "temple_engine"
    provider_keys = load_provider_keys()
    local_adapter = config.get("upstream_binary") if config else None

    print("Temple status")
    print(f"Temple home:      {GLOBAL_HOME}")
    print(f"Installed:        {'yes' if CONFIG_PATH.exists() else 'no'}")
    print(f"Config path:      {CONFIG_PATH}")
    print(f"Runtime env:      {RUNTIME_ENV_PATH} ({'present' if RUNTIME_ENV_PATH.exists() else 'missing'})")
    print(f"Engine binary:    {engine_path} ({'present' if Path(engine_path).exists() else 'missing'})")
    print(
        f"Launcher:         {launcher_path} ({'present' if local_adapter and Path(launcher_path).exists() else ('not installed' if not local_adapter else 'missing')})"
    )
    print(
        f"Wrapper:          {wrapper_path} ({'present' if local_adapter and wrapper_path.exists() else ('not installed' if not local_adapter else 'missing')})"
    )
    provider_wrappers = [
        f"{provider_runtime_name(provider)} ({'present' if provider_wrapper_path(provider).exists() else 'missing'})"
        for provider in SUPPORTED_PROVIDERS
    ]
    print(f"Hosted launchers: {', '.join(provider_wrappers)}")
    print(f"PATH prefers it:  {'yes' if local_adapter and path_prefers_wrapper(wrapper_path) else 'no'}")
    if config:
        print(f"Upstream binary:  {local_adapter if local_adapter else 'none'}")
        default_target = config.get("default_model")
        print(f"Default target:   {default_target if default_target else 'none'}")
        print(f"Shell mode:       {shell_integration_mode_from_config(config)}")
        print(f"Hosted transport: {hosted_transport_mode_from_config(config)}")
        models = config.get("installed_models", [])
        if isinstance(models, list) and models:
            print(f"Known targets:    {len(models)} recorded")
        else:
            print("Known targets:    none recorded")
    else:
        print("Upstream binary:  unknown")
        print("Default target:   none")
        print("Shell mode:       unknown")
        print("Hosted transport: unknown")
        print("Known targets:    none recorded")
    print(f"Request endpoint: {adapter_request_endpoint() if local_adapter else 'none'}")
    if provider_keys:
        print(f"Hosted APIs:      {', '.join(provider_label(provider) for provider in provider_keys)}")
    else:
        print("Hosted APIs:      none configured")


def run_temple_doctor() -> int:
    problems: list[str] = []
    notes: list[str] = []
    config = load_existing_config()
    runtime_name = runtime_name_from_config(config)
    wrapper_path = wrapper_path_for_runtime(runtime_name)
    launcher_path = Path(str(config.get("launcher_path", launcher_path_for(runtime_name)))) if config else launcher_path_for(runtime_name)
    engine_path = Path(str(config.get("engine_binary", ENGINE_DIR / "temple_engine"))) if config else ENGINE_DIR / "temple_engine"
    local_adapter = config.get("upstream_binary") if config else None

    print("Temple doctor")

    config_ok = CONFIG_PATH.exists()
    runtime_env_ok = RUNTIME_ENV_PATH.exists()
    engine_ok = Path(engine_path).exists()
    local_launcher_ok = bool(local_adapter and Path(launcher_path).exists())
    local_wrapper_ok = bool(local_adapter and wrapper_path.exists())
    hosted_launchers_present = 0
    hosted_wrappers_present = 0

    if not config_ok:
        problems.append(f"Temple config missing: {CONFIG_PATH}")
    if not runtime_env_ok:
        problems.append(f"Temple runtime env missing: {RUNTIME_ENV_PATH}")
    if not engine_ok:
        problems.append(f"Temple engine missing: {engine_path}")
    if local_adapter:
        if not local_launcher_ok:
            problems.append(f"Temple launcher missing: {launcher_path}")
    else:
        notes.append("No local adapter is currently attached")
    if local_adapter:
        if not local_wrapper_ok:
            problems.append(f"Temple wrapper missing: {wrapper_path}")
    else:
        notes.append("No local adapter wrapper is currently installed")

    for provider in SUPPORTED_PROVIDERS:
        launcher = provider_launcher_path(provider)
        wrapper = provider_wrapper_path(provider)
        if launcher.exists():
            hosted_launchers_present += 1
        else:
            notes.append(f"Hosted launcher missing: {launcher}")
        if wrapper.exists():
            hosted_wrappers_present += 1
        else:
            notes.append(f"Hosted wrapper missing: {wrapper}")
    path_prefers = bool(local_adapter and path_prefers_wrapper(wrapper_path))
    if local_adapter and not path_prefers:
        notes.append(f"PATH does not currently prefer the Temple wrapper: {wrapper_path}")

    try:
        compiler = detect_c_compiler()
        compiler_ok = True
    except SystemExit as exc:
        compiler_ok = False
        problems.append(str(exc))

    upstream = find_upstream_binary()
    if not upstream:
        notes.append("No local ollama adapter is currently available on PATH")

    shell_block_present = False
    if BASHRC_PATH.exists():
        bashrc_text = BASHRC_PATH.read_text(encoding="utf-8")
        if PATH_BLOCK_BEGIN in bashrc_text and PATH_BLOCK_END in bashrc_text:
            shell_block_present = True
        elif local_adapter:
            notes.append(f"Temple PATH block is not present in {BASHRC_PATH}")
    else:
        notes.append(f"Shell rc file not found: {BASHRC_PATH}")

    shell_integration = shell_integration_mode_from_config(config)
    if shell_integration == "launcher-only":
        notes.append("Temple is configured for launcher-only mode")
    hosted_transport = hosted_transport_mode_from_config(config)
    if hosted_transport == "native":
        notes.append("Hosted launchers are set to native mode; they will fail clearly until a native hosted transport path is available")

    provider_keys = load_provider_keys()
    if not provider_keys:
        notes.append("No hosted provider keys configured")

    print(f"  Core install:      {'ok' if config_ok and runtime_env_ok and engine_ok else 'needs attention'}")
    print(f"  Local adapter:     {Path(str(local_adapter)).name if local_adapter else 'none attached'}")
    if local_adapter:
        print(f"  Local wrapper:     {'ok' if local_launcher_ok and local_wrapper_ok and path_prefers else 'needs attention'}")
    else:
        print("  Local wrapper:     not installed")
    print(f"  Hosted launchers:  {hosted_launchers_present}/{len(SUPPORTED_PROVIDERS)} launchers, {hosted_wrappers_present}/{len(SUPPORTED_PROVIDERS)} wrappers")
    print(f"  Shell integration: {shell_integration}{' (PATH block present)' if shell_block_present else ''}")
    print(f"  Hosted transport:  {hosted_transport}")
    print(f"  C compiler:        {'ok' if compiler_ok else 'missing'}")
    print(f"  Provider keys:     {', '.join(provider_keys) if provider_keys else 'none configured'}")

    if notes:
        print("")
        for note in notes:
            print(f"[note] {note}")

    if problems:
        print("")
        for problem in problems:
            print(f"[fail] {problem}")
        return 1

    print("")
    print("Temple doctor found no hard failures.")
    return 0


def uninstall_temple(assume_yes: bool) -> None:
    config = load_existing_config()
    runtime_name = runtime_name_from_config(config)
    wrapper_path = wrapper_path_for_runtime(runtime_name)
    launcher_path = Path(str(config.get("launcher_path", launcher_path_for(runtime_name)))) if config else launcher_path_for(runtime_name)

    if not assume_yes and not prompt_yes_no("Remove Temple from this user account now?", default=False):
        print("Temple uninstall cancelled.")
        return

    removed_paths: list[str] = []
    removed_actions: list[str] = []
    if wrapper_path.exists():
        wrapper_path.unlink()
        removed_paths.append(str(wrapper_path))
    for provider in SUPPORTED_PROVIDERS:
        hosted_wrapper = provider_wrapper_path(provider)
        if hosted_wrapper.exists():
            hosted_wrapper.unlink()
            removed_paths.append(str(hosted_wrapper))
    if GLOBAL_HOME.exists():
        shutil.rmtree(GLOBAL_HOME)
        removed_paths.append(str(GLOBAL_HOME))
    if remove_path_block():
        removed_actions.append(f"Temple PATH block removed from {BASHRC_PATH}")

    print("Temple uninstall complete.")
    if removed_paths or removed_actions:
        print("Removed:")
        for item in removed_paths:
            print(f"  - {item}")
        for item in removed_actions:
            print(f"  - {item}")
    else:
        print("Nothing needed removing.")
    print("Open a new shell if you want PATH changes to take effect immediately.")


def print_usage_examples(default_target: str | None, launcher_path: Path) -> None:
    print("")
    print("Next steps:")
    if default_target:
        print(f"  1. Try Temple now: ollama run \"hello\"")
    else:
        print("  1. Try Temple with an explicit target: ollama run some-target \"hello\"")
        print("  2. If you need a default later: temple --discover-targets")
    print("  3. Check the install any time: temple --status")
    print("  4. Run a health check: temple --doctor")
    print("  5. Configure hosted providers later: temple --configure-providers")
    print(f"  Direct launcher for plain WSL command mode: {launcher_path} run some-target \"hello\"")


def ensure_global_config(
    upstream_binary: str | None,
    engine_binary: Path,
    engine_compiler: str,
    default_model: str | None,
    installed_models: list[str],
    shell_integration: str,
    hosted_transport: str,
) -> None:
    GLOBAL_HOME.mkdir(parents=True, exist_ok=True)
    RUN_ROOT.mkdir(parents=True, exist_ok=True)
    MODELS_PATH.write_text(
        "".join(f"{model}\n" for model in installed_models),
        encoding="utf-8",
    )
    runtime_name = Path(upstream_binary).name if upstream_binary else "ollama"
    resolved_upstream = str(Path(upstream_binary).resolve()) if upstream_binary else None
    runtime_env = (
        f"TEMPLE_UPSTREAM_BINARY={shlex.quote(resolved_upstream or '')}\n"
        f"TEMPLE_ENGINE_BINARY={shlex.quote(str(engine_binary.resolve()))}\n"
        f"TEMPLE_MODELS_FILE={shlex.quote(str(MODELS_PATH.resolve()))}\n"
        f"TEMPLE_DEFAULT_MODEL={shlex.quote(default_model or '')}\n"
        f"TEMPLE_HOSTED_TRANSPORT={shlex.quote(hosted_transport)}\n"
    )
    RUNTIME_ENV_PATH.write_text(runtime_env, encoding="utf-8")
    CONFIG_PATH.write_text(
        json.dumps(
            {
                "upstream_binary": resolved_upstream,
                "engine_binary": str(engine_binary.resolve()),
                "launcher_path": str(launcher_path_for(upstream_binary)) if upstream_binary else None,
                "engine_source": str(ENGINE_SOURCE.resolve()),
                "engine_compiler": str(Path(engine_compiler).resolve()),
                "runtime_name": runtime_name,
                "default_model": default_model,
                "installed_models": installed_models,
                "provider_keys_path": str(PROVIDER_KEYS_PATH.resolve()),
                "shell_integration": shell_integration,
                "hosted_transport": hosted_transport,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def ensure_direct_launcher(upstream_binary: str) -> Path:
    ENGINE_DIR.mkdir(parents=True, exist_ok=True)
    launcher_path = launcher_path_for(upstream_binary)
    launcher_path.write_text(
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        "\n"
        "TEMPLE_HOME=\"$HOME/.temple\"\n"
        "RUNTIME_ENV=\"$TEMPLE_HOME/runtime.env\"\n"
        "\n"
        "if [[ ! -f \"$RUNTIME_ENV\" ]]; then\n"
        "  echo 'Temple runtime env missing. Run `temple` first.' >&2\n"
        "  exit 1\n"
        "fi\n"
        "\n"
        "# shellcheck disable=SC1090\n"
        "source \"$RUNTIME_ENV\"\n"
        "\n"
        "flag_takes_value() {\n"
        "  case \"$1\" in\n"
        "    --dimensions|--format|--keepalive|--think|--width|--height|--steps|--seed|--negative)\n"
        "      return 0\n"
        "      ;;\n"
        "    *)\n"
        "      return 1\n"
        "      ;;\n"
        "  esac\n"
        "}\n"
        "\n"
        "model_is_installed() {\n"
        "  [[ -n \"${TEMPLE_MODELS_FILE:-}\" && -f \"$TEMPLE_MODELS_FILE\" ]] && grep -Fxq -- \"$1\" \"$TEMPLE_MODELS_FILE\"\n"
        "}\n"
        "\n"
        "build_forward_tokens() {\n"
        "  local -n out_ref=$1\n"
        "  local insert_model_at=\"\"\n"
        "  out_ref=()\n"
        "  if [[ -z \"$model_index\" ]]; then\n"
        "    if [[ -n \"$first_pos\" ]]; then\n"
        "      insert_model_at=\"$first_pos\"\n"
        "    else\n"
        "      insert_model_at=\"${#run_tokens[@]}\"\n"
        "    fi\n"
        "  fi\n"
        "  for idx in \"${!run_tokens[@]}\"; do\n"
        "    if [[ -n \"$insert_model_at\" && \"$idx\" == \"$insert_model_at\" ]]; then\n"
        "      out_ref+=(\"$selected_model\")\n"
        "      insert_model_at=\"\"\n"
        "    fi\n"
        "    if [[ -n \"$prompt_index\" && \"$idx\" == \"$prompt_index\" ]]; then\n"
        "      continue\n"
        "    fi\n"
        "    out_ref+=(\"${run_tokens[$idx]}\")\n"
        "  done\n"
        "  if [[ -n \"$insert_model_at\" ]]; then\n"
        "    out_ref+=(\"$selected_model\")\n"
        "  fi\n"
        "}\n"
        "\n"
        "if [[ $# -eq 0 ]]; then\n"
        "  exec \"$TEMPLE_UPSTREAM_BINARY\"\n"
        "fi\n"
        "\n"
        "if [[ \"$1\" != 'run' ]]; then\n"
        "  exec \"$TEMPLE_UPSTREAM_BINARY\" \"$@\"\n"
        "fi\n"
        "\n"
        "shift\n"
        "run_tokens=(\"$@\")\n"
        "first_pos=''\n"
        "second_pos=''\n"
        "skip_next=0\n"
        "\n"
        "for idx in \"${!run_tokens[@]}\"; do\n"
        "  arg=\"${run_tokens[$idx]}\"\n"
        "  if (( skip_next )); then\n"
        "    skip_next=0\n"
        "    continue\n"
        "  fi\n"
        "  if [[ \"$arg\" == '--' ]]; then\n"
        "    rem_start=$((idx + 1))\n"
        "    if (( rem_start < ${#run_tokens[@]} )); then\n"
        "      first_pos=\"$rem_start\"\n"
        "    fi\n"
        "    if (( rem_start + 1 < ${#run_tokens[@]} )); then\n"
        "      second_pos=\"$((rem_start + 1))\"\n"
        "    fi\n"
        "    break\n"
        "  fi\n"
        "  if [[ \"$arg\" == -* ]]; then\n"
        "    if [[ \"$arg\" != *=* ]] && flag_takes_value \"$arg\"; then\n"
        "      skip_next=1\n"
        "    fi\n"
        "    continue\n"
        "  fi\n"
        "  if [[ -z \"$first_pos\" ]]; then\n"
        "    first_pos=\"$idx\"\n"
        "    continue\n"
        "  fi\n"
        "  if [[ -z \"$second_pos\" ]]; then\n"
        "    second_pos=\"$idx\"\n"
        "    break\n"
        "  fi\n"
        "done\n"
        "\n"
        "selected_model=\"${TEMPLE_DEFAULT_MODEL:-}\"\n"
        "model_index=''\n"
        "prompt_index=''\n"
        "\n"
        "if [[ -n \"$first_pos\" ]]; then\n"
        "  candidate=\"${run_tokens[$first_pos]}\"\n"
        "  if [[ -n \"$second_pos\" ]]; then\n"
        "    selected_model=\"$candidate\"\n"
        "    model_index=\"$first_pos\"\n"
        "    prompt_index=\"$second_pos\"\n"
        "  elif [[ ! -t 0 ]]; then\n"
        "    selected_model=\"$candidate\"\n"
        "    model_index=\"$first_pos\"\n"
        "  elif model_is_installed \"$candidate\"; then\n"
        "    selected_model=\"$candidate\"\n"
        "    model_index=\"$first_pos\"\n"
        "  elif [[ -n \"$selected_model\" ]]; then\n"
        "    prompt_index=\"$first_pos\"\n"
        "  else\n"
        "    selected_model=\"$candidate\"\n"
        "    model_index=\"$first_pos\"\n"
        "  fi\n"
        "fi\n"
        "\n"
        "if [[ -z \"$selected_model\" ]]; then\n"
        "  echo 'Temple has no active model. Run `temple` first and choose one.' >&2\n"
        "  exit 1\n"
        "fi\n"
        "\n"
        "build_forward_tokens forward_tokens\n"
        "\n"
        "if [[ -n \"$prompt_index\" || ! -t 0 ]]; then\n"
        "  tmp_prompt=$(mktemp)\n"
        "  trap 'rm -f \"$tmp_prompt\"' EXIT\n"
        "  if [[ -n \"$prompt_index\" ]]; then\n"
        "    printf '%s' \"${run_tokens[$prompt_index]}\" > \"$tmp_prompt\"\n"
        "  else\n"
        "    cat > \"$tmp_prompt\"\n"
        "  fi\n"
        "  context_limit=\"${TEMPLE_CONTEXT_LIMIT:-4096}\"\n"
        "  timeout_seconds=\"${TEMPLE_TIMEOUT_SECONDS:-120}\"\n"
        "  \"$TEMPLE_ENGINE_BINARY\" runtime-call --model \"$selected_model\" --prompt-file \"$tmp_prompt\" \\\n"
        "    --context-limit \"$context_limit\" --timeout-seconds \"$timeout_seconds\"\n"
        "  exit $?\n"
        "fi\n"
        "\n"
        "exec \"$TEMPLE_UPSTREAM_BINARY\" run \"${forward_tokens[@]}\"\n",
        encoding="utf-8",
    )
    current_mode = launcher_path.stat().st_mode
    launcher_path.chmod(current_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return launcher_path


def ensure_provider_launcher(provider: str, helper_path: Path) -> Path:
    ENGINE_DIR.mkdir(parents=True, exist_ok=True)
    launcher_path = provider_launcher_path(provider)
    provider_env = provider_base_url_env_name(provider)
    provider_key_env = provider_key_env_name(provider)
    launcher_path.write_text(
        f"""#!/usr/bin/env bash
set -euo pipefail

TEMPLE_HOME="$HOME/.temple"
RUNTIME_ENV="$TEMPLE_HOME/runtime.env"
PROVIDER_ENV="$TEMPLE_HOME/provider_keys.env"

if [[ ! -f "$RUNTIME_ENV" ]]; then
  echo 'Temple runtime env missing. Run `temple` first.' >&2
  exit 1
fi

# shellcheck disable=SC1090
source "$RUNTIME_ENV"
if [[ -f "$PROVIDER_ENV" ]]; then
  # shellcheck disable=SC1090
  source "$PROVIDER_ENV"
fi

if [[ $# -eq 0 || "$1" != 'run' ]]; then
  echo 'usage: {provider_runtime_name(provider)} run <target> [prompt]' >&2
  exit 1
fi

shift
selected_model="${{1:-}}"
if [[ -z "$selected_model" ]]; then
  echo 'Temple {provider_label(provider)} runtime needs an explicit target.' >&2
  exit 1
fi
shift

tmp_prompt=$(mktemp)
tmp_monolith=$(mktemp)
cleanup() {{
  rm -f "$tmp_prompt" "$tmp_monolith"
}}
trap cleanup EXIT

if [[ $# -gt 0 ]]; then
  printf '%s' "$1" > "$tmp_prompt"
elif [[ ! -t 0 ]]; then
  cat > "$tmp_prompt"
else
  echo 'Temple {provider_label(provider)} runtime needs a prompt argument or stdin.' >&2
  exit 1
fi

timeout_seconds="${{TEMPLE_TIMEOUT_SECONDS:-120}}"
python_bin="${{TEMPLE_PYTHON_BIN:-python3}}"
transport_mode="${{TEMPLE_HOSTED_TRANSPORT:-auto}}"

if [[ -z "${{{provider_key_env}:-}}" ]]; then
  echo 'Temple {provider_label(provider)} key is not configured. Run `temple --configure-providers`.' >&2
  exit 1
fi

if [[ "$transport_mode" == "native" ]]; then
  echo 'Temple {provider_label(provider)} native hosted transport is not available yet. Use `temple --hosted-transport helper` or `auto`.' >&2
  exit 1
fi

"$TEMPLE_ENGINE_BINARY" runtime --model "$selected_model" --prompt-file "$tmp_prompt" > "$tmp_monolith"
{provider_key_env}="${{{provider_key_env}}}" {provider_env}="${{{provider_env}:-{PROVIDER_DEFAULT_BASE_URLS[provider]}}}" "$python_bin" {shlex.quote(str(helper_path))} --backend {provider} --model "$selected_model" --prompt-file "$tmp_monolith" --timeout-seconds "$timeout_seconds"
""",
        encoding="utf-8",
    )
    current_mode = launcher_path.stat().st_mode
    launcher_path.chmod(current_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return launcher_path


def transport_help_label(mode: str) -> str:
    if mode == "helper":
        return "helper"
    if mode == "native":
        return "native"
    return "auto"


def cleanup_previous_local_adapter(existing_config: dict, new_upstream_binary: str | None) -> None:
    previous_upstream = str(existing_config.get("upstream_binary", "")).strip()
    if not previous_upstream:
        return

    previous_runtime = runtime_name_from_config(existing_config)
    previous_wrapper = wrapper_path_for_runtime(previous_runtime)
    previous_launcher_value = existing_config.get("launcher_path")
    if previous_launcher_value:
        previous_launcher = Path(str(previous_launcher_value))
    else:
        previous_launcher = launcher_path_for(previous_runtime)

    if new_upstream_binary:
        resolved_new = str(Path(new_upstream_binary).resolve())
        if resolved_new == str(Path(previous_upstream).resolve()):
            return

    if previous_wrapper.exists():
        previous_wrapper.unlink()
    if previous_launcher.exists():
        previous_launcher.unlink()


def ensure_global_wrapper(upstream_binary: str, launcher_path: Path) -> Path:
    WRAPPER_DIR.mkdir(parents=True, exist_ok=True)
    wrapper_path = WRAPPER_DIR / Path(upstream_binary).name
    wrapper_path.write_text(
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        f"exec {shlex.quote(str(launcher_path))} \"$@\"\n",
        encoding="utf-8",
    )
    current_mode = wrapper_path.stat().st_mode
    wrapper_path.chmod(current_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return wrapper_path


def ensure_provider_wrapper(provider: str, launcher_path: Path) -> Path:
    WRAPPER_DIR.mkdir(parents=True, exist_ok=True)
    wrapper_path = provider_wrapper_path(provider)
    wrapper_path.write_text(
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        f"exec {shlex.quote(str(launcher_path))} \"$@\"\n",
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
    lines = [
        (" _____ _____ __  __ ____  _     _____ ", "      /\\"),
        ("|_   _| ____|  \\/  |  _ \\| |   | ____|", "   /\\ || /\\"),
        ("  | | |  _| | |\\/| | |_) | |   |  _|  ", "  /==\\||/==\\"),
        ("  | | | |___| |  | |  __/| |___| |___ ", "     ||||"),
        ("  |_| |_____|_|  |_|_|   |_____|_____|", "    /_||_\\"),
    ]

    if not color:
        return [f"{word}{icon}" for word, icon in lines]

    colored_lines = []
    for index, (word, icon) in enumerate(lines):
        word_color = FG_YELLOW if index < 2 else FG_WHITE
        icon_color = FG_CYAN if index < 2 else FG_BLUE
        colored_lines.append(
            paint(word, fg=word_color, enabled=True) + paint(icon, fg=icon_color, enabled=True)
        )
    return colored_lines


def print_banner(
    upstream_binary: str | None,
    engine_binary: Path,
    launcher_path: Path,
    wrapper_path: Path,
    default_model: str | None,
    setup_mode: str,
    shell_integration: str,
    hosted_transport: str,
) -> None:
    print("")
    print("Temple install complete")
    print(f"Local adapter:    {Path(upstream_binary).name if upstream_binary else 'none attached'}")
    if setup_mode == "discover":
        print("Discovery:        completed")
    elif setup_mode == "attach":
        print("Discovery:        skipped (adapter attached)")
    elif setup_mode == "manual":
        print("Discovery:        skipped (manual default)")
    else:
        print("Discovery:        skipped")
    if default_model:
        print(f"Default target:   {default_model}")
    else:
        print("Default target:   none")
    if shell_integration == "persistent":
        print("Shell mode:       persistent")
    else:
        print("Shell mode:       launcher-only")
    if hosted_transport == "auto":
        print("Hosted transport: auto")
    elif hosted_transport == "helper":
        print("Hosted transport: helper")
    else:
        print("Hosted transport: native")
    configured_providers = [provider_label(provider) for provider in SUPPORTED_PROVIDERS if provider in load_provider_keys()]
    if configured_providers:
        print(f"Hosted APIs:      {', '.join(configured_providers)}")
    else:
        print("Hosted APIs:      none configured")
    if upstream_binary:
        print(f"Local wrapper:    {wrapper_path}")
    else:
        print("Local wrapper:    not installed")
    print_usage_examples(default_model, launcher_path)


def main() -> None:
    parser = build_arg_parser()
    args = parser.parse_args()
    provider_command_count = sum(
        1 for enabled in (args.configure_providers, args.provider_status, bool(args.set_provider_key), bool(args.clear_provider_key)) if enabled
    )
    runtime_command_count = sum(
        1
        for enabled in (
            args.discover_targets,
            args.skip_discovery,
            bool(args.default_target),
            args.clear_default,
            args.list_targets,
            args.attach_ollama,
            bool(args.attach_adapter),
            bool(args.hosted_transport),
            args.status,
            args.doctor,
            args.uninstall,
        )
        if enabled
    )

    if provider_command_count and runtime_command_count:
        fail("Choose either runtime setup flags or provider-key management flags in one command, not both.")
    if provider_command_count > 1:
        fail("Choose one provider-key management action at a time.")

    if args.provider_status:
        print_provider_status(load_provider_keys())
        return

    if args.set_provider_key:
        configure_single_provider(args.set_provider_key)
        return

    if args.clear_provider_key:
        label = provider_label(args.clear_provider_key)
        if clear_provider_key(args.clear_provider_key):
            print(f"{label} key cleared from Temple's user-level config.")
        else:
            print(f"{label} was not configured.")
        return

    if args.configure_providers:
        configure_providers_interactive()
        return

    if sum(1 for enabled in (args.status, args.doctor, args.uninstall) if enabled) > 1:
        fail("Choose one operational command at a time.")

    if args.status:
        print_temple_status()
        return

    if args.doctor:
        raise SystemExit(run_temple_doctor())

    if args.uninstall:
        uninstall_temple(args.yes)
        return

    existing = load_existing_config()
    if existing and not has_install_management_request(args):
        print_installed_overview(existing)
        return

    engine_compiler = detect_c_compiler()
    engine_binary = build_engine_binary(engine_compiler)
    current_default = existing.get("default_model")
    requested_adapter = resolve_requested_adapter(args)
    upstream_binary = requested_adapter or find_upstream_binary()

    setup_mode = resolve_setup_mode(args, upstream_binary, current_default)
    shell_integration = resolve_shell_integration_mode(args, existing)
    hosted_transport = resolve_hosted_transport_mode(args, existing)

    if setup_mode == "quit":
        print("Temple setup cancelled.")
        return

    recorded_models = existing.get("installed_models", [])
    if not isinstance(recorded_models, list):
        recorded_models = []
    models: list[str] = list(recorded_models)
    default_model = current_default

    if setup_mode == "list":
        if not upstream_binary:
            fail("Temple has no local adapter attached, so there are no local targets to list.")
        print("")
        print("Temple target discovery is explicit in this mode.")
        print(f"Temple is about to ask the backend adapter for its exposed targets using: {adapter_target_list_command(upstream_binary)}")
        print(f"Temple will send runtime requests to: {adapter_request_endpoint()}")
        print("")
        print_targets(list_adapter_targets(upstream_binary))
        return

    if setup_mode == "discover":
        if not upstream_binary:
            fail("Temple has no local adapter attached, so discovery is not available yet. Install ollama first or use hosted launchers.")
        print("")
        print("Temple target discovery is enabled for this run.")
        print(f"Temple is asking the backend adapter for its exposed targets using: {adapter_target_list_command(upstream_binary)}")
        print(f"Temple will send runtime requests to: {adapter_request_endpoint()}")
        models = list_adapter_targets(upstream_binary)
        if not models:
            print("Temple did not find any targets from the current adapter.")
            default_model = None if args.clear_default else current_default
        elif args.default_target:
            default_model = args.default_target
        elif not sys.stdin.isatty() or not sys.stdout.isatty():
            default_model = current_default if current_default in models else models[0]
        else:
            default_model = choose_default_model(models, current_default)
    elif setup_mode == "attach":
        print("")
        print("Temple local adapter attach mode is enabled.")
        if upstream_binary:
            print(f"Temple attached the local adapter `{Path(upstream_binary).name}` without running discovery.")
        default_model = current_default
    elif setup_mode == "manual":
        if not upstream_binary:
            fail("Temple has no local adapter attached, so a local default target cannot be set yet.")
        if args.clear_default:
            default_model = None
        elif args.default_target is not None:
            default_model = args.default_target
        else:
            default_model = prompt_manual_default(current_default)
        print("")
        print("Temple manual binding mode is enabled.")
        print("Temple did not inspect adapter-exposed targets.")
    else:
        print("")
        print("Temple passive install mode is enabled.")
        print("Temple did not inspect adapter-exposed targets.")
        if current_default:
            print(f"Existing default target preserved: {current_default}")
        else:
            print("You can still use Temple by naming the target explicitly in each call.")

    ensure_global_config(
        upstream_binary,
        engine_binary,
        engine_compiler,
        default_model,
        models,
        shell_integration,
        hosted_transport,
    )
    cleanup_previous_local_adapter(existing, upstream_binary)
    if upstream_binary:
        launcher_path = ensure_direct_launcher(upstream_binary)
        wrapper_path = ensure_global_wrapper(upstream_binary, launcher_path)
    else:
        launcher_path = launcher_path_for("ollama")
        wrapper_path = wrapper_path_for_runtime("ollama")
    provider_helper_path = ensure_provider_runtime_helper()
    for provider in SUPPORTED_PROVIDERS:
        hosted_launcher = ensure_provider_launcher(provider, provider_helper_path)
        ensure_provider_wrapper(provider, hosted_launcher)
    if upstream_binary and shell_integration == "persistent":
        updated_path = ensure_path_block()
    else:
        updated_path = False
        if shell_integration == "launcher-only":
            remove_path_block()
    print_banner(
        upstream_binary,
        engine_binary,
        launcher_path,
        wrapper_path,
        default_model,
        setup_mode,
        shell_integration,
        hosted_transport,
    )
    if sys.stdin.isatty() and sys.stdout.isatty() and prompt_yes_no("Configure hosted API providers now?", default=False):
        configure_providers_interactive()
    if updated_path:
        print("")
        print("Temple added ~/.local/bin to ~/.bashrc.")
        print("Open a new shell, or run: source ~/.bashrc")
    elif shell_integration == "launcher-only":
        print("")
        print("Temple did not change your shell startup files.")
    elif not upstream_binary:
        print("")
        print("Temple did not install a local adapter wrapper because no local adapter was found.")


if __name__ == "__main__":
    main()
