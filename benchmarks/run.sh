#!/usr/bin/env sh
set -eu

ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
BENCHMARKS_DIR="$ROOT_DIR/benchmarks"
ITERATIONS="${1:-10}"
STAMP=$(date +%Y%m%d-%H%M%S)
RESULTS_DIR="$BENCHMARKS_DIR/results/$STAMP"
RECORDS_FILE="$RESULTS_DIR/records.tsv"
SUMMARY_FILE="$RESULTS_DIR/summary.txt"
SUMMARY_DATA_FILE="$RESULTS_DIR/summary.dat"
REPORT_FILE="$RESULTS_DIR/report.html"

mkdir -p "$RESULTS_DIR"

json_field() {
    awk -v key="\"$2\"" '
        $0 ~ key {
            line = $0
            sub(/.*"[^"]+":[[:space:]]*/, "", line)
            sub(/[[:space:]]*,?[[:space:]]*$/, "", line)
            gsub(/"/, "", line)
            print line
            exit
        }
    ' "$1"
}

append_record() {
    metrics_file=$1
    pipeline=$2
    task_name=$3
    run_number=$4

    success=$(json_field "$metrics_file" success)
    compile_attempts=$(json_field "$metrics_file" compile_attempts)
    repair_loops=$(json_field "$metrics_file" repair_loops)
    unresolved_refs=$(json_field "$metrics_file" unresolved_refs)
    time_seconds=$(json_field "$metrics_file" time_seconds)
    tokens_used=$(json_field "$metrics_file" tokens_used)
    tests_passed=$(json_field "$metrics_file" tests_passed)

    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
        "$pipeline" \
        "$task_name" \
        "$run_number" \
        "$success" \
        "$compile_attempts" \
        "$repair_loops" \
        "$unresolved_refs" \
        "$time_seconds" \
        "$tokens_used" \
        "$tests_passed" >> "$RECORDS_FILE"
}

bar() {
    percentage=$1
    width=24
    filled=$(awk -v pct="$percentage" -v width="$width" 'BEGIN { printf "%d", (pct / 100.0) * width + 0.5 }')
    if [ "$filled" -gt "$width" ]; then
        filled=$width
    fi
    empty=$((width - filled))
    printf '['
    printf '%*s' "$filled" '' | tr ' ' '#'
    printf '%*s' "$empty" '' | tr ' ' '.'
    printf ']'
}

printf 'pipeline\ttask\trun\tsuccess\tcompile_attempts\trepair_loops\tunresolved_refs\ttime_seconds\ttokens_used\ttests_passed\n' > "$RECORDS_FILE"

for task_dir in "$BENCHMARKS_DIR"/task_*; do
    [ -d "$task_dir" ] || continue
    task_name=$(basename "$task_dir")

    for run_number in $(seq 1 "$ITERATIONS"); do
        padded_run=$(printf '%02d' "$run_number")

        temple_run_id="${task_name}-temple-${padded_run}"
        temple_snapshots="$RESULTS_DIR/snapshots/temple"
        temple_output="$RESULTS_DIR/output/temple"
        "$ROOT_DIR/temple" \
            "$task_dir/temple_prompt.temple" \
            --run-id "$temple_run_id" \
            --snapshot-root "$temple_snapshots" \
            --output-root "$temple_output" >/dev/null 2>&1 || true
        append_record "$temple_snapshots/$temple_run_id/metrics.json" temple "$task_name" "$run_number"

        baseline_run_dir="$RESULTS_DIR/baseline/$task_name/$padded_run"
        mkdir -p "$baseline_run_dir"
        "$task_dir/baseline/run.sh" "$baseline_run_dir" >/dev/null 2>&1 || true
        append_record "$baseline_run_dir/metrics.json" baseline "$task_name" "$run_number"
    done
done

awk -F '\t' '
    NR == 1 { next }
    {
        count[$1]++
        success[$1] += ($4 == "true")
        tests[$1] += ($10 == "true")
        compile[$1] += $5 + 0
        repairs[$1] += $6 + 0
        unresolved[$1] += $7 + 0
        runtime[$1] += $8 + 0
        tokens[$1] += $9 + 0
    }
    END {
        for (pipeline in count) {
            printf "%s|%d|%.1f|%.1f|%.4f|%.2f|%.2f|%.2f|%.2f\n",
                pipeline,
                count[pipeline],
                100.0 * success[pipeline] / count[pipeline],
                100.0 * tests[pipeline] / count[pipeline],
                runtime[pipeline] / count[pipeline],
                compile[pipeline] / count[pipeline],
                repairs[pipeline] / count[pipeline],
                unresolved[pipeline] / count[pipeline],
                tokens[pipeline] / count[pipeline]
        }
    }
' "$RECORDS_FILE" > "$SUMMARY_DATA_FILE"

{
    printf 'Temple Benchmark Summary\n'
    printf 'Run set: %s\n' "$STAMP"
    printf 'Iterations per task: %s\n\n' "$ITERATIONS"
    printf '%-10s %-6s %-9s %-8s %-10s %-11s %-11s %-12s %-10s\n' \
        'Pipeline' 'Runs' 'Success%' 'Tests%' 'Avg Time' 'Avg Compile' 'Avg Repairs' 'Avg Unresolved' 'Avg Tokens'

    for pipeline in temple baseline; do
        line=$(grep "^$pipeline|" "$SUMMARY_DATA_FILE" || true)
        if [ -n "$line" ]; then
            IFS='|' read -r name runs success_pct tests_pct avg_time avg_compile avg_repairs avg_unresolved avg_tokens <<EOF
$line
EOF
            printf '%-10s %-6s %-9s %-8s %-10s %-11s %-11s %-12s %-10s\n' \
                "$name" \
                "$runs" \
                "${success_pct}%" \
                "${tests_pct}%" \
                "${avg_time}s" \
                "$avg_compile" \
                "$avg_repairs" \
                "$avg_unresolved" \
                "$avg_tokens"
        fi
    done

    printf '\nSuccess Rate\n'
    for pipeline in temple baseline; do
        line=$(grep "^$pipeline|" "$SUMMARY_DATA_FILE" || true)
        if [ -n "$line" ]; then
            IFS='|' read -r name runs success_pct tests_pct avg_time avg_compile avg_repairs avg_unresolved avg_tokens <<EOF
$line
EOF
            printf '%-10s ' "$name"
            bar "$success_pct"
            printf ' %s%%\n' "$success_pct"
        fi
    done
} > "$SUMMARY_FILE"

{
    printf '<!doctype html>\n'
    printf '<html lang="en">\n'
    printf '<head>\n'
    printf '  <meta charset="utf-8">\n'
    printf '  <title>Temple Benchmark Report</title>\n'
    printf '  <style>\n'
    printf '    :root { color-scheme: light; --ink: #1e2430; --muted: #5d6471; --bg: #f5f1e8; --panel: #fffdf7; --line: #d8cdbb; --temple: #1f6f78; --baseline: #b94e48; }\n'
    printf '    body { margin: 0; font-family: Georgia, "Times New Roman", serif; background: linear-gradient(180deg, #efe5d2 0%%, #f8f5ef 100%%); color: var(--ink); }\n'
    printf '    main { max-width: 980px; margin: 0 auto; padding: 40px 24px 56px; }\n'
    printf '    h1 { margin: 0 0 8px; font-size: 2.4rem; }\n'
    printf '    p { color: var(--muted); }\n'
    printf '    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 18px; margin-top: 28px; }\n'
    printf '    .card { background: var(--panel); border: 1px solid var(--line); border-radius: 18px; padding: 20px; box-shadow: 0 14px 32px rgba(42, 33, 18, 0.08); }\n'
    printf '    .pipeline { margin: 0 0 6px; font-size: 1.4rem; text-transform: capitalize; }\n'
    printf '    .metric { margin: 12px 0; }\n'
    printf '    .metric strong { display: block; font-size: 0.92rem; letter-spacing: 0.04em; text-transform: uppercase; color: var(--muted); }\n'
    printf '    .value { font-size: 1.8rem; margin-top: 4px; }\n'
    printf '    .bar { margin-top: 6px; height: 14px; border-radius: 999px; background: #ece4d8; overflow: hidden; }\n'
    printf '    .fill { height: 100%%; }\n'
    printf '    table { width: 100%%; border-collapse: collapse; margin-top: 28px; background: var(--panel); border-radius: 16px; overflow: hidden; }\n'
    printf '    th, td { padding: 14px 16px; border-bottom: 1px solid var(--line); text-align: left; }\n'
    printf '    th { background: #f3ebdf; font-size: 0.84rem; letter-spacing: 0.05em; text-transform: uppercase; }\n'
    printf '    tr:last-child td { border-bottom: none; }\n'
    printf '  </style>\n'
    printf '</head>\n'
    printf '<body>\n'
    printf '  <main>\n'
    printf '    <h1>Temple Benchmark Report</h1>\n'
    printf '    <p>Run set %s with %s iterations per task. The goal is fast human comparison, not a wall of logs.</p>\n' "$STAMP" "$ITERATIONS"
    printf '    <section class="grid">\n'

    for pipeline in temple baseline; do
        line=$(grep "^$pipeline|" "$SUMMARY_DATA_FILE" || true)
        if [ -n "$line" ]; then
            IFS='|' read -r name runs success_pct tests_pct avg_time avg_compile avg_repairs avg_unresolved avg_tokens <<EOF
$line
EOF
            color='var(--temple)'
            if [ "$name" = "baseline" ]; then
                color='var(--baseline)'
            fi
            printf '      <article class="card">\n'
            printf '        <h2 class="pipeline">%s</h2>\n' "$name"
            printf '        <div class="metric"><strong>Runs</strong><div class="value">%s</div></div>\n' "$runs"
            printf '        <div class="metric"><strong>Success Rate</strong><div class="value">%s%%</div><div class="bar"><div class="fill" style="width:%s%%;background:%s;"></div></div></div>\n' "$success_pct" "$success_pct" "$color"
            printf '        <div class="metric"><strong>Tests Passed</strong><div class="value">%s%%</div><div class="bar"><div class="fill" style="width:%s%%;background:%s;"></div></div></div>\n' "$tests_pct" "$tests_pct" "$color"
            printf '        <div class="metric"><strong>Average Time</strong><div class="value">%ss</div></div>\n' "$avg_time"
            printf '        <div class="metric"><strong>Average Compile Attempts</strong><div class="value">%s</div></div>\n' "$avg_compile"
            printf '        <div class="metric"><strong>Average Repair Loops</strong><div class="value">%s</div></div>\n' "$avg_repairs"
            printf '        <div class="metric"><strong>Average Unresolved References</strong><div class="value">%s</div></div>\n' "$avg_unresolved"
            printf '      </article>\n'
        fi
    done

    printf '    </section>\n'
    printf '    <table>\n'
    printf '      <thead><tr><th>Pipeline</th><th>Runs</th><th>Success</th><th>Tests</th><th>Avg Time</th><th>Avg Compile</th><th>Avg Repairs</th><th>Avg Unresolved</th><th>Avg Tokens</th></tr></thead>\n'
    printf '      <tbody>\n'

    for pipeline in temple baseline; do
        line=$(grep "^$pipeline|" "$SUMMARY_DATA_FILE" || true)
        if [ -n "$line" ]; then
            IFS='|' read -r name runs success_pct tests_pct avg_time avg_compile avg_repairs avg_unresolved avg_tokens <<EOF
$line
EOF
            printf '        <tr><td>%s</td><td>%s</td><td>%s%%</td><td>%s%%</td><td>%ss</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>\n' \
                "$name" "$runs" "$success_pct" "$tests_pct" "$avg_time" "$avg_compile" "$avg_repairs" "$avg_unresolved" "$avg_tokens"
        fi
    done

    printf '      </tbody>\n'
    printf '    </table>\n'
    printf '  </main>\n'
    printf '</body>\n'
    printf '</html>\n'
} > "$REPORT_FILE"

printf 'Benchmark results written to %s\n' "$RESULTS_DIR"
printf 'Summary: %s\n' "$SUMMARY_FILE"
printf 'Report: %s\n' "$REPORT_FILE"
