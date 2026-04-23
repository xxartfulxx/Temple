#!/usr/bin/env sh
set -eu

RUN_DIR=$1
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
TASK_DIR=$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)
SOURCE_DIR="$RUN_DIR/source"
BUILD_LOG="$RUN_DIR/build_result.txt"
METRICS_FILE="$RUN_DIR/metrics.json"
BIN_PATH="$RUN_DIR/baseline_bin"

mkdir -p "$SOURCE_DIR"
cp -R "$SCRIPT_DIR/include" "$SOURCE_DIR/"
cp -R "$SCRIPT_DIR/src" "$SOURCE_DIR/"

start_ns=$(date +%s%N)

{
    printf 'Baseline compile\n'
    if cc \
        "$SOURCE_DIR/src/main.c" \
        "$SOURCE_DIR/src/app.c" \
        -I"$SOURCE_DIR/include" \
        -o "$BIN_PATH"; then
        compile_status=0
    else
        compile_status=1
    fi
} > "$BUILD_LOG" 2>&1
tests_passed=false

if [ "$compile_status" -eq 0 ]; then
    if "$TASK_DIR/test.sh" "$SOURCE_DIR" >> "$BUILD_LOG" 2>&1; then
        tests_passed=true
    else
        compile_status=1
    fi
fi

end_ns=$(date +%s%N)
elapsed_ns=$((end_ns - start_ns))
time_seconds=$(awk -v ns="$elapsed_ns" 'BEGIN { printf "%.6f", ns / 1000000000 }')

if [ "$compile_status" -eq 0 ]; then
    success=true
else
    success=false
fi

cat > "$METRICS_FILE" <<EOF
{
  "pipeline": "baseline",
  "run_id": "$(basename "$RUN_DIR")",
  "success": $success,
  "compile_attempts": 1,
  "repair_loops": 0,
  "unresolved_refs": 0,
  "time_seconds": $time_seconds,
  "tokens_used": 0,
  "tests_ran": true,
  "tests_passed": $tests_passed,
  "snapshot_dir": "$RUN_DIR",
  "output_dir": "$SOURCE_DIR"
}
EOF

[ "$compile_status" -eq 0 ]
