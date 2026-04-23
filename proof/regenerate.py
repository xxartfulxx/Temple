#!/usr/bin/env python3
import argparse
import subprocess
import sys
from pathlib import Path

from build_corpora import DEFAULT_SAMPLE_CORPUS_IDS, build_payloads, select_payloads, write_payloads


ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parent


def regenerate_corpora(sample: bool = False) -> None:
    output_dir = ROOT / ("sample_corpora" if sample else "corpora")
    payloads = build_payloads()
    selected_ids = DEFAULT_SAMPLE_CORPUS_IDS if sample else ()
    written_paths = write_payloads(output_dir, select_payloads(payloads, selected_ids))
    label = "sample" if sample else "full"
    print(f"Regenerated {label} corpora in {output_dir}")
    for path in written_paths:
        print(f" - {path.name}")


def run_command(arguments: list[str]) -> None:
    subprocess.run(arguments, cwd=REPO_ROOT, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Regenerate local Temple proof corpora and benchmark outputs.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    corpora_parser = subparsers.add_parser("corpora", help="Regenerate the full local proof corpus set.")
    corpora_parser.add_argument(
        "--sample",
        action="store_true",
        help="Refresh the small committed sample set instead of the full local corpus set.",
    )

    run_parser = subparsers.add_parser("run", help="Regenerate full corpora, then run one proof benchmark.")
    run_parser.add_argument("--model", default="qwen2.5:0.5b", help="Local Ollama model to use.")
    run_parser.add_argument("--max-attempts", type=int, default=3, help="Maximum retries per question.")
    run_parser.add_argument("--context-limit", type=int, default=4096, help="Pinned Ollama num_ctx setting.")
    run_parser.add_argument("--timeout-seconds", type=int, default=120, help="Per-request timeout for Ollama calls.")
    run_parser.add_argument("--publication-mode", action="store_true", help="Fail if the frozen publication corpus set has changed.")
    run_parser.add_argument(
        "--installed-temple",
        action="store_true",
        help="Run the Temple side through the installed Temple wrapper.",
    )

    repeat_parser = subparsers.add_parser("repeat", help="Regenerate full corpora, then run repeated proof benchmarks.")
    repeat_parser.add_argument("--model", default="qwen2.5:0.5b", help="Local Ollama model to use.")
    repeat_parser.add_argument("--runs", type=int, default=3, help="Number of repeated runs to execute.")
    repeat_parser.add_argument("--max-attempts", type=int, default=3, help="Maximum retries per question.")
    repeat_parser.add_argument("--context-limit", type=int, default=4096, help="Pinned Ollama num_ctx setting.")
    repeat_parser.add_argument("--timeout-seconds", type=int, default=120, help="Per-request timeout for Ollama calls.")
    repeat_parser.add_argument("--publication-mode", action="store_true", help="Use the frozen publication corpus/question set.")
    repeat_parser.add_argument(
        "--installed-temple",
        action="store_true",
        help="Run the Temple side through the installed Temple wrapper.",
    )

    args = parser.parse_args()

    if args.command == "corpora":
        regenerate_corpora(sample=args.sample)
        return

    regenerate_corpora(sample=False)

    if args.command == "run":
        command = [
            sys.executable,
            "proof/run.py",
            "--model",
            args.model,
            "--max-attempts",
            str(args.max_attempts),
            "--context-limit",
            str(args.context_limit),
            "--timeout-seconds",
            str(args.timeout_seconds),
        ]
        if args.publication_mode:
            command.append("--publication-mode")
        if args.installed_temple:
            command.append("--installed-temple")
        run_command(command)
        return

    command = [
        sys.executable,
        "proof/repeat_runs.py",
        "--model",
        args.model,
        "--runs",
        str(args.runs),
        "--max-attempts",
        str(args.max_attempts),
        "--context-limit",
        str(args.context_limit),
        "--timeout-seconds",
        str(args.timeout_seconds),
    ]
    if args.publication_mode:
        command.append("--publication-mode")
    if args.installed_temple:
        command.append("--installed-temple")
    run_command(command)


if __name__ == "__main__":
    main()
