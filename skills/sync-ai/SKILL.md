---
name: sync-ai
description: >-
  공통 AI 설정 마스터(~/.agents/mcp.json, ~/.agents/skills/)와 Claude 플러그인 스킬을
  Antigravity(Gemini), Claude Code, Codex(GPT) 3개 플랫폼에 동기화한다.
  사용자가 "/sync-ai", "AI 설정 동기화", "MCP 동기화", "스킬 동기화", "새 MCP 추가해줘"를 요청할 때 사용한다.
---

# sync-ai — Gemini · Claude · Codex 통합 설정 동기화

## 단일 원본 (Single Source of Truth)

- **공통 MCP 마스터**: `~/.agents/mcp.json`
- **머신별 워크스페이스 설정 (선택)**: `~/.agents/sync-ai.json` (`{"workspaces": ["~/path/to/workspace"]}`)
- **워크스페이스 직접 스킬**: `<워크스페이스>/.claude/skills/<skill-name>/SKILL.md` — 그 워크스페이스에서만 쓰는 스킬. Claude Code 는 이 폴더를 직접 읽고, sync-ai 는 `<워크스페이스>/.agents/skills/` 에 Antigravity·Codex 용 링크만 만든다.
- **공통 직접 스킬**: `~/.agents/skills/<skill-name>/SKILL.md`
- **실행 스크립트**: `~/.local/bin/sync-ai` (미설치 시 플러그인의 `scripts/sync-ai.py` 직접 실행 또는 `./setup-sync-ai.sh`)

## 실행 절차

1. **MCP 추가·수정 요청이 함께 있는 경우**
   - `~/.agents/mcp.json`의 `mcpServers`에 항목을 추가하거나 수정한다.
   - `targets`를 생략하면 `["antigravity", "claude", "codex"]` 3개 플랫폼 모두에 반영된다.
   - 특정 플랫폼에 이미 플러그인으로 로드된 MCP라면 중복 방지를 위해 `targets`를 필요한 플랫폼으로 제한한다.
   - 사내 프록시/사설 CA 환경에서 HTTPS를 호출하는 Stdio MCP는 필요 시 `env`에 `NODE_EXTRA_CA_CERTS` 또는 `SSL_CERT_FILE`을 포함한다.
2. **워크스페이스 묻기** — 실행할 때마다 사용자에게 묻는다. 에이전트는 Bash 로 실행해 터미널 입력을 받을 수 없으므로, 스크립트 대신 에이전트가 묻고 결과를 옵션으로 넘긴다.
   - 선택지: 1) 전역만 2) 다른 경로 입력, 그리고 `~/.agents/sync-ai.json` 의 `workspaces` 에 저장된 경로를 3번부터 함께 보여준다.
   - 홈 폴더(`~`)를 고르면 전역만으로 실행한다. 홈을 워크스페이스로 쓰면 `~/.agents/skills`(전역 원본)에 링크가 생기기 때문이다.
3. **동기화 실행** — 2단계 답에 맞춰 옵션을 붙인다. 옵션을 주면 스크립트는 묻지 않는다.
   ```bash
   sync-ai --no-workspace              # 1) 전역만
   sync-ai --workspace <경로>          # 2) 또는 저장된 경로
   ```
   *(PATH에 없으면 `python3 ~/.local/bin/sync-ai` 또는 플러그인 경로의 `scripts/sync-ai.py` 실행)*
4. **검증 및 보고**
   - 출력된 플랫폼별 MCP/스킬 반영 건수를 확인한다.
   - `~/.codex/config.toml`이 존재하면 TOML 파싱 오류 여부를 확인한다:
     ```bash
     python3 -c 'import tomllib, pathlib; tomllib.load(open(pathlib.Path.home()/".codex/config.toml", "rb")); print("TOML OK")'
     ```
   - 결과를 플랫폼별(Antigravity · Claude · Codex)로 간결하게 요약 보고하고, 변경 사항은 새 세션/재시작부터 적용됨을 안내한다.
