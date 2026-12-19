#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$SCRIPT_DIR/statusline/statusline.py"
chmod +x "$SRC"

# 공통 agent-system 환경 초기화 실행
if [ -f "$SCRIPT_DIR/setup.sh" ]; then
  bash "$SCRIPT_DIR/setup.sh" --from-statusline
fi

# Claude Code · Antigravity · Codex 중 설치된 도구에 상태바 설치 (설정은 백업 후 머지)
python3 "$SCRIPT_DIR/statusline/install.py" "$SRC"
