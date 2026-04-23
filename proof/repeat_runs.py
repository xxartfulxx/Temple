#!/usr/bin/env python3
import argparse
import json
import math
import statistics
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List


PRIMARY_WIN_METRICS = (
    "exact_rate",
    "seconds_per_correct",
    "correct_per_minute",
)


def load_json(path: Path) -> Dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def metric_mean(rows: List[float]) -> float:
    return statistics.mean(rows) if rows else 0.0


def metric_stdev(rows: List[float]) -> float:
    return statistics.pstdev(rows) if len(rows) > 1 else 0.0


def seconds_per_correct_is_better(temple_value: float, baseline_value: float) -> bool:
    if math.isinf(temple_value) and math.isinf(baseline_value):
        return False
    if math.isinf(baseline_value):
        return True
    if math.isinf(temple_value):
        return False
    return temple_value < baseline_value


def run_single_benchmark(repo_root: Path, args: argparse.Namespace) -> Path:
    command = [
        "python3",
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

    completed = subprocess.run(
        command,
        cwd=repo_root,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    run_dir: Path | None = None
    for line in completed.stdout.splitlines():
        prefix = "Temple proof results written to "
        if line.startswith(prefix):
            run_dir = Path(line[len(prefix):].strip())
            break
    if run_dir is None:
        raise SystemExit(f"unable to determine run directory from output:\n{completed.stdout}")
    if not run_dir.exists():
        raise SystemExit(f"reported run directory does not exist: {run_dir}")
    return run_dir


def render_batch_summary(batch_dir: Path, aggregate: Dict[str, object]) -> None:
    path = batch_dir / "aggregate_summary.txt"
    with path.open("w", encoding="utf-8") as handle:
        handle.write("Temple Repeat-Run Proof Summary\n")
        handle.write(f"Batch: {aggregate['batch_id']}\n")
        handle.write(f"Model: {aggregate['model_name']}\n")
        handle.write(f"Runs: {aggregate['run_count']}\n")
        handle.write(f"Temple execution path: {aggregate['temple_execution_path']}\n")
        handle.write(f"Publication mode: {aggregate['publication_mode']}\n\n")

        handle.write(
            f"{'Pipeline':<10} {'Exact% Mean':<12} {'Exact% SD':<10} "
            f"{'Sec/Correct Mean':<18} {'Sec/Correct SD':<16} "
            f"{'Correct/Min Mean':<18} {'Correct/Min SD':<15} {'AvgTry Mean':<12}\n"
        )
        for pipeline in ("temple", "baseline"):
            item = aggregate["pipelines"][pipeline]
            handle.write(
                f"{pipeline:<10} "
                f"{item['exact_rate_mean']:<12.3f} "
                f"{item['exact_rate_stdev']:<10.3f} "
                f"{item['seconds_per_correct_mean']:<18.3f} "
                f"{item['seconds_per_correct_stdev']:<16.3f} "
                f"{item['correct_per_minute_mean']:<18.3f} "
                f"{item['correct_per_minute_stdev']:<15.3f} "
                f"{item['avg_attempts_mean']:<12.3f}\n"
            )

        handle.write("\n")
        handle.write(f"Temple won all primary metrics in {aggregate['full_primary_wins']}/{aggregate['run_count']} runs.\n")
        handle.write(f"Temple won exact rate in {aggregate['metric_wins']['exact_rate']}/{aggregate['run_count']} runs.\n")
        handle.write(
            f"Temple won seconds per correct in {aggregate['metric_wins']['seconds_per_correct']}/{aggregate['run_count']} runs.\n"
        )
        handle.write(
            f"Temple won correct answers per minute in {aggregate['metric_wins']['correct_per_minute']}/{aggregate['run_count']} runs.\n"
        )
        handle.write("\n")
        handle.write("Child runs:\n")
        for child in aggregate["child_runs"]:
            handle.write(f"- {child['run_id']}: {child['summary_path']}\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Repeat the frozen Temple proof benchmark and aggregate the results.")
    parser.add_argument("--model", required=True, help="Local Ollama model to use.")
    parser.add_argument("--runs", type=int, default=3, help="Number of repeated runs to execute.")
    parser.add_argument("--max-attempts", type=int, default=3, help="Maximum retries per question.")
    parser.add_argument("--context-limit", type=int, default=4096, help="Pinned Ollama num_ctx setting.")
    parser.add_argument("--timeout-seconds", type=int, default=120, help="Per-request timeout for Ollama calls.")
    parser.add_argument("--publication-mode", action="store_true", help="Use the frozen publication corpus/question set.")
    parser.add_argument(
        "--installed-temple",
        action="store_true",
        help="Run the Temple side through the installed Temple wrapper.",
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    batch_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-repeat"
    batch_dir = repo_root / "proof" / "results" / batch_id
    batch_dir.mkdir(parents=True, exist_ok=True)

    child_runs = []
    temple_exact_rates: List[float] = []
    baseline_exact_rates: List[float] = []
    temple_seconds_per_correct: List[float] = []
    baseline_seconds_per_correct: List[float] = []
    temple_correct_per_minute: List[float] = []
    baseline_correct_per_minute: List[float] = []
    temple_avg_attempts: List[float] = []
    baseline_avg_attempts: List[float] = []
    metric_wins = {metric: 0 for metric in PRIMARY_WIN_METRICS}
    full_primary_wins = 0
    temple_execution_path = "installed-wrapper" if args.installed_temple else "internal-proof-shortcut"

    for index in range(1, args.runs + 1):
        run_dir = run_single_benchmark(repo_root, args)
        results = load_json(run_dir / "results.json")
        metadata = load_json(run_dir / "RUN_METADATA.json")
        aggregated = results["aggregated"]
        temple = aggregated["temple"]
        baseline = aggregated["baseline"]

        temple_exact_rates.append(float(temple["exact_rate"]))
        baseline_exact_rates.append(float(baseline["exact_rate"]))
        temple_seconds_per_correct.append(float(temple["seconds_per_correct"]))
        baseline_seconds_per_correct.append(float(baseline["seconds_per_correct"]))
        temple_correct_per_minute.append(float(temple["correct_per_minute"]))
        baseline_correct_per_minute.append(float(baseline["correct_per_minute"]))
        temple_avg_attempts.append(float(temple["avg_attempts"]))
        baseline_avg_attempts.append(float(baseline["avg_attempts"]))

        exact_rate_win = float(temple["exact_rate"]) > float(baseline["exact_rate"])
        seconds_per_correct_win = seconds_per_correct_is_better(
            float(temple["seconds_per_correct"]),
            float(baseline["seconds_per_correct"]),
        )
        correct_per_minute_win = float(temple["correct_per_minute"]) > float(baseline["correct_per_minute"])

        if exact_rate_win:
            metric_wins["exact_rate"] += 1
        if seconds_per_correct_win:
            metric_wins["seconds_per_correct"] += 1
        if correct_per_minute_win:
            metric_wins["correct_per_minute"] += 1
        if exact_rate_win and seconds_per_correct_win and correct_per_minute_win:
            full_primary_wins += 1

        child_runs.append(
            {
                "repeat_index": index,
                "run_id": metadata["run_id"],
                "summary_path": str((run_dir / "summary.txt").resolve()),
                "report_path": str((run_dir / "report.html").resolve()),
                "run_metadata_path": str((run_dir / "RUN_METADATA.json").resolve()),
                "temple_exact_rate": float(temple["exact_rate"]),
                "baseline_exact_rate": float(baseline["exact_rate"]),
                "temple_seconds_per_correct": float(temple["seconds_per_correct"]),
                "baseline_seconds_per_correct": float(baseline["seconds_per_correct"]),
                "temple_correct_per_minute": float(temple["correct_per_minute"]),
                "baseline_correct_per_minute": float(baseline["correct_per_minute"]),
                "temple_avg_attempts": float(temple["avg_attempts"]),
                "baseline_avg_attempts": float(baseline["avg_attempts"]),
                "temple_execution_path": metadata.get("temple_execution_path"),
            }
        )

    aggregate = {
        "batch_id": batch_id,
        "model_name": args.model,
        "publication_mode": args.publication_mode,
        "temple_execution_path": temple_execution_path,
        "run_count": args.runs,
        "metric_wins": metric_wins,
        "full_primary_wins": full_primary_wins,
        "child_runs": child_runs,
        "pipelines": {
            "temple": {
                "exact_rate_mean": metric_mean(temple_exact_rates),
                "exact_rate_stdev": metric_stdev(temple_exact_rates),
                "seconds_per_correct_mean": metric_mean(temple_seconds_per_correct),
                "seconds_per_correct_stdev": metric_stdev(temple_seconds_per_correct),
                "correct_per_minute_mean": metric_mean(temple_correct_per_minute),
                "correct_per_minute_stdev": metric_stdev(temple_correct_per_minute),
                "avg_attempts_mean": metric_mean(temple_avg_attempts),
                "avg_attempts_stdev": metric_stdev(temple_avg_attempts),
            },
            "baseline": {
                "exact_rate_mean": metric_mean(baseline_exact_rates),
                "exact_rate_stdev": metric_stdev(baseline_exact_rates),
                "seconds_per_correct_mean": metric_mean(baseline_seconds_per_correct),
                "seconds_per_correct_stdev": metric_stdev(baseline_seconds_per_correct),
                "correct_per_minute_mean": metric_mean(baseline_correct_per_minute),
                "correct_per_minute_stdev": metric_stdev(baseline_correct_per_minute),
                "avg_attempts_mean": metric_mean(baseline_avg_attempts),
                "avg_attempts_stdev": metric_stdev(baseline_avg_attempts),
            },
        },
    }

    (batch_dir / "aggregate_results.json").write_text(
        json.dumps(aggregate, indent=2) + "\n",
        encoding="utf-8",
    )
    render_batch_summary(batch_dir, aggregate)

    print(f"Temple repeat-run proof written to {batch_dir}")
    print(f"Aggregate summary: {batch_dir / 'aggregate_summary.txt'}")
    print(f"Aggregate results: {batch_dir / 'aggregate_results.json'}")


if __name__ == "__main__":
    main()
