#!/usr/bin/env bash
# build.sh — final-week macOS / Linux 兼容构建入口（直接转发至统一跨平台构建程序 build.py）
# 用法：bash build.sh --input src/lecture.md --metadata src/metadata.json --output 复习讲义-科目.pdf

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
exec python3 "$SCRIPT_DIR/build.py" "$@"
