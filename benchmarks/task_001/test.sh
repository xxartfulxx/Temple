#!/usr/bin/env sh
set -eu

TARGET_DIR=$1
BIN_PATH="$TARGET_DIR/task_001_bin"

cc \
    "$TARGET_DIR/src/main.c" \
    "$TARGET_DIR/src/app.c" \
    -I"$TARGET_DIR/include" \
    -o "$BIN_PATH"

OUTPUT=$("$BIN_PATH")

[ "$OUTPUT" = "5 9" ]
