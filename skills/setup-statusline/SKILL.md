---
name: setup-statusline
description: Use when the user wants to install, reinstall, or update the agent-system custom status bar (statusLine / 상태바 / TUI 하단 표시줄) — e.g., "/agent-system:setup-statusline", "상태바 설치", "statusline 설정", "TUI 상태바 세팅". Installs it at once into every installed CLI — Claude Code and Antigravity get the bundled 2-line script, Codex gets similar built-in items in config.toml.
---

# setup-statusline — 상태바를 설치된 모든 CLI에 한 번에 설치

이 플러그인에 번들된 `setup-statusline.sh`를 실행한다. 어느 CLI에서 실행하든 이 머신에 설치된 도구 전부에 설치된다. 스크립트는 고정 위치 `~/.agent-system/statusline/statusline.py`에 복사되고 각 도구는 그 복사본을 가리키므로, 원본(저장소·플러그인 캐시)이 바뀌거나 지워져도 깨지지 않는다. 플러그인을 업데이트한 뒤에는 이 스킬을 다시 실행해야 새 버전이 반영된다.

| 도구 | 설치 내용 |
|---|---|
| Claude Code | `~/.claude/statusline.py` → 고정 복사본 심링크, `~/.claude/settings.json`의 `statusLine` |
| Antigravity | `~/.gemini/antigravity-cli/`가 있으면 같은 고정 복사본으로 심링크, 그 폴더 `settings.json`의 `statusLine` |
| Codex | `~/.codex/`가 있으면 `config.toml`의 `[tui] status_line`에 내장 항목 목록 (Codex는 사용자 스크립트를 실행하지 않아 모양은 다름) |

바꾸는 설정 파일과 직접 만든 기존 스크립트는 각 도구의 `backups/` 폴더에 먼저 백업된다.

## 절차

1. 스크립트 위치를 정한다. **이 SKILL.md가 있는 폴더에서 두 단계 위**(`<이 스킬 폴더>/../../setup-statusline.sh`)가 플러그인 루트다. 그 경로에 파일이 있으면 `SCRIPT_PATH`로 쓴다. 스킬 폴더를 알 수 없거나 그 경로에 파일이 없으면(스킬이 바로가기로 연결된 경우 등) 아래 순서로 찾는다:
   ```bash
   SCRIPT_PATH="${CLAUDE_PLUGIN_ROOT:+$CLAUDE_PLUGIN_ROOT/setup-statusline.sh}"
   # 도구별 플러그인 사본: 각 캐시에서 가장 높은 버전 (옛 버전 캐시가 여러 개 남아 있을 수 있다)
   for d in "$HOME/.claude/plugins/cache/agent-system/agent-system" "$HOME/.codex/plugins/cache/agent-system/agent-system"; do
     [ -f "$SCRIPT_PATH" ] || SCRIPT_PATH="$(ls "$d"/*/setup-statusline.sh 2>/dev/null | sort -V | tail -1)"
   done
   [ -f "$SCRIPT_PATH" ] || SCRIPT_PATH="$HOME/.gemini/config/plugins/agent-system/setup-statusline.sh"
   [ -f "$SCRIPT_PATH" ] || { echo "setup-statusline.sh를 찾을 수 없습니다 — agent-system 플러그인이 설치돼 있는지 확인하세요" >&2; exit 1; }
   ```
   - 현재 폴더의 `./setup-statusline.sh`나 `find`로 찾은 첫 파일은 쓰지 않는다. 엉뚱한 스크립트나 옛 버전이 실행될 수 있다.
2. 실행한다: `bash "$SCRIPT_PATH"`
3. 스크립트 출력(도구별 심링크 경로 · 설정 경로 · 건너뛴 도구)을 사용자에게 그대로 전한다.
4. 마지막에 안내한다: **"각 도구의 새 세션 또는 재시작 후 입력창 아래에 상태바가 나타납니다."**

스크립트가 0이 아닌 코드로 종료하면(`! <도구>: …` 줄이 그 도구를 건너뛴 이유다 — 예: 설정 파일을 읽을 수 없음) 출력을 보여주고 원인을 설명한다. 나머지 도구는 설치된 상태다. 그 외 다른 작업은 하지 않는다.
