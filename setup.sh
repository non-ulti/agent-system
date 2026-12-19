#!/usr/bin/env bash
# agent-system 공통 초기화 스크립트 (Claude Code, Antigravity, Codex 공통)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AGENT_SYSTEM_DIR="$HOME/.agent-system"
CLAUDE_DIR="$HOME/.claude"

# 기존 ~/.claude/agent-system 호환 심링크 생성
if [ -d "$CLAUDE_DIR/agent-system" ] && [ ! -e "$AGENT_SYSTEM_DIR" ]; then
  echo "• 기존 Claude Code 핸드오프 데이터를 발견하여 ~/.agent-system 으로 심링크 연결합니다."
  ln -s "$CLAUDE_DIR/agent-system" "$AGENT_SYSTEM_DIR"
fi

mkdir -p "$AGENT_SYSTEM_DIR/bin" "$AGENT_SYSTEM_DIR/handoffs" "$AGENT_SYSTEM_DIR/wiki"
# 심링크가 아니라 복사: 저장소 브랜치 전환이나 플러그인 캐시(버전별 폴더) 정리에도
# 어느 폴더에서 시작한 세션이든 깨지지 않게 한다. 새 버전은 setup.sh를 다시 돌릴 때 반영.
for tool in handoff-index.sh wiki-index.sh; do
  rm -f "$AGENT_SYSTEM_DIR/bin/$tool"   # 예전 심링크가 있으면 링크만 지운다(원본은 그대로)
  cp "$SCRIPT_DIR/scripts/$tool" "$AGENT_SYSTEM_DIR/bin/$tool"
  chmod +x "$AGENT_SYSTEM_DIR/bin/$tool"
done

echo "✓ agent-system 공통 환경 설정 완료!"
echo "  핸드오프 저장소: $AGENT_SYSTEM_DIR/handoffs"
echo "  전역 위키 저장소: $AGENT_SYSTEM_DIR/wiki"
echo "  도구:            $AGENT_SYSTEM_DIR/bin/{handoff-index.sh,wiki-index.sh}"

if [ -d "$CLAUDE_DIR" ] && [ "${1:-}" != "--from-statusline" ]; then
  echo ""
  echo "※ Claude Code 상태바(statusLine)도 설정하시려면 아래 스크립트를 실행하세요:"
  echo "  $SCRIPT_DIR/setup-statusline.sh"
fi
