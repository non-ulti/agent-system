# agent-system

여러 AI 에이전트 CLI에서 함께 쓰는 공통 플러그인. **Claude Code**, **Antigravity (Google)**, **Codex CLI (OpenAI)** 등 다양한 AI 플랫폼에서 공통으로 공유하는 작업 컨벤션과 세션 핸드오프를 제공합니다.

어느 AI CLI에서든 작업을 멈출 때 저장하고, 다른 AI CLI에서 이어서 작업할 수 있습니다.

## 담긴 것

- **save-context** — 현재 세션을 `~/.agent-system/handoffs/<슬러그>.md`로 저장. 자동 압축과 달리 다음 세션이 다시 알아낼 수 없는 것(사용자 지시, 해봤는데 안 된 방법, 조사로 확인한 사실)을 `놓치면 안 되는 것`으로 골라 그대로 남기고, repo 상태는 `handoff-index.sh baseline` 기준값으로 기록. 완료(`--done`) 시 장기 보존할 지식은 `wiki` 편입을 제안
- **load-context** — 저장된 핸드오프를 현재 repo 상태와 대조해 브리핑. `놓치면 안 되는 것`은 요약 없이 그대로 전하고, 작업 중 압축되면 핸드오프를 다시 읽는다
- **wiki** — 위치 기반 LLM Wiki 지식베이스. 위키 하나가 적용 범위 하나다: repo 전용은 `<repo>/docs/wiki`, 여러 repo 공통은 상위 폴더의 `docs/wiki`, 어디서나 쓰는 지식은 `~/.agent-system/wiki`이고, 위키 바로 아래가 카테고리 폴더다. 조회할 때는 현재 위치에서 위로 올라가며 만나는 위키를 가까운 순으로 모두 보고 전역 위키를 본다. `wiki-index.sh`를 통해 `wiki.tsv` 색인·`index.md` 목차·`log.md` 변경 이력을 일관되게 유지하며 아키텍처·도메인·트러블슈팅 지식을 누적·조회·점검(lint)한다. 위키는 `init`으로 만들고, git에서 뺀 위키가 들어오지 않는 작업 폴더(예: git worktree)는 `link`로 연결한다(위키는 기본으로 이 기기에서만 git 무시(local)되고, `--ignore shared`로 팀 전체 무시, `--ignore none`으로 커밋할 수 있다)
- **sync-ai** — 공통 마스터(`~/.agents/mcp.json`, `~/.agents/skills/`)와 Claude 플러그인 스킬을 Antigravity(Gemini) · Claude Code · Codex(GPT) 3개 플랫폼에 동기화
- **setup-statusline** (스킬) — 입력창 아래 커스텀 상태바(브랜치·모델·토큰·비용·컨텍스트·한도)를 Claude Code·Antigravity·Codex 중 설치된 도구에 한 번에 설치

스킬은 슬래시 커맨드(`/agent-system:save-context` 등) 또는 자연어("컨텍스트 저장해줘", "이어서 하자")로 자유롭게 호출됩니다.

## 플랫폼별 설치 (머신당 1회)

### 1. Claude Code
```bash
/plugin marketplace add NonUlti/agent-system
/plugin install agent-system@agent-system
```
(또는 셸에서 `claude plugin marketplace add NonUlti/agent-system && claude plugin install agent-system@agent-system`)

### 2. OpenAI Codex CLI
```bash
codex plugin marketplace add NonUlti/agent-system
codex plugin add agent-system@agent-system
```

### 3. Google Antigravity
```bash
git clone https://github.com/non-ulti/agent-system.git   # 이미 받아 둔 repo가 있으면 생략
agy plugin install /path/to/agent-system
```
(`agy plugin install`은 GitHub 주소를 받지 않고 로컬 폴더만 받는다. 폴더를 복사해 설치하므로 repo를 `git pull`한 뒤 다시 실행해야 업데이트된다.)

---

## 공통 초기화 (권장)

플러그인 설치 후 로컬 환경에 공통 핸드오프 디렉토리(`~/.agent-system`) 및 스크립트 도구를 심링크합니다:
```bash
./setup.sh
```
*기존 `~/.claude/agent-system`에 저장된 이전 핸드오프 내역이 있다면 자동으로 심링크되어 보존됩니다.*

## 사용법

- **작업을 멈출 때:** `/agent-system:save-context` (또는 "컨텍스트 저장")
- **이어서 할 때:** `/agent-system:load-context` (또는 "지난번 작업 복원", "이어서 하자")
- **컨텍스트가 차기 전에 저장한다.** 자동 압축이 먼저 일어나면 압축 이전의 디테일은 save도 되살릴 수 없다(그 경우 save가 빠졌을 수 있는 부분을 알려 준다).
- **repo 규칙은 AGENTS.md로.** 작업이 끝나도 유효한 규칙(테스트 명령의 함정 등)을 찾으면 save가 그 repo의 `AGENTS.md`에 옮기자고 제안한다. AGENTS.md는 세 CLI가 공통으로 읽지만, Claude Code는 `CLAUDE.md`가 있으면 AGENTS.md를 읽지 않으므로 CLAUDE.md에 `@AGENTS.md` 한 줄을 함께 제안한다(2026-11 실측).
- **GitHub·GitLab 모두 쓸 수 있다.** 기준값에 원격 종류가 남아, PR/MR 상태를 확인할 때 `gh`/`glab` 중 맞는 도구를 고른다(조회는 사용자가 원할 때만).

어느 CLI에서 저장하든 공통 저장소(`~/.agent-system`)에 기록되므로, **Claude Code에서 저장하고 Codex나 Antigravity에서 복원하여 이어서 작업**할 수 있습니다.

## 업데이트 (내용 수정 후)

1. `skills/` 등 수정
2. 버전 bump — `.claude-plugin/plugin.json`, `marketplace.json`, 그리고 루트 `plugin.json` 3곳의 `version` 일치
3. 검증: `agy plugin validate .`
4. `git commit` & `git push`
5. 각 머신에서 플러그인 업데이트:
   - Claude: `/plugin marketplace update agent-system` → `/plugin update agent-system`
   - Codex: `codex plugin marketplace upgrade agent-system`
   - Antigravity: repo에서 `git pull` 후 `agy plugin install /path/to/agent-system`

## 개발/로컬 테스트

push 전 로컬 작업 트리로 검증:
```
claude plugin marketplace add ~/agent-system
claude plugin install agent-system@agent-system
```
주의: install은 커밋 SHA로 스냅샷을 뜬다. 파일을 고쳤다면 커밋 + 버전 bump 후 marketplace update / plugin update 하고 세션을 재시작해야 반영된다.

`scripts/wiki-index.sh`를 고쳤다면 `scripts/tests/wiki-index-test.sh`를 실행해 기존 동작이 그대로인지 확인한다(임시 폴더에서만 동작, 실제 `~/.agent-system`은 건드리지 않음).

## statusLine (커스텀 상태바)

입력창 아래에 브랜치 · 모델 · effort · 비용 / 컨텍스트막대 · 토큰 · 한도를 표시하는 2줄 상태바.

설치 (머신당 1회) — 둘 중 하나:

- **플러그인으로 쓰는 경우 (권장):** 아무 CLI에서 `setup-statusline` 스킬 실행 (Claude Code는 `/agent-system:setup-statusline`)
- **repo에서 직접:** `./setup-statusline.sh`

어느 CLI에서 실행하든 설치된 도구 전부에 설치한다(바꾸는 파일은 각 도구의 `backups/`에 먼저 백업). 스크립트는 먼저 고정 위치 `~/.agent-system/statusline/statusline.py`에 **복사**하고 각 도구는 그 복사본을 가리킨다 — 저장소 브랜치 전환·폴더 이동·플러그인 캐시 정리에도 깨지지 않으며, 새 버전은 설치를 다시 실행할 때 반영된다:

| 도구 | 설치 내용 |
|---|---|
| Claude Code | `~/.claude/statusline.py` → 고정 복사본 심링크, `~/.claude/settings.json`의 `statusLine` |
| Antigravity | `~/.gemini/antigravity-cli/statusline.py` → 같은 고정 복사본 심링크, 그 폴더 `settings.json`의 `statusLine` |
| Codex | `~/.codex/config.toml`의 `[tui] status_line`에 내장 항목 목록 — 사용자 스크립트를 실행하지 않아 모양은 다름 |

- 스크립트 하나가 Claude(`rate_limits`)와 Antigravity(`quota`) 입력 형식을 모두 처리한다. 형식 예시는 `statusline/fixture_antigravity.json`.
- 시스템 `python3`만 사용(외부 의존성 없음). 새 세션/재시작에서 반영된다.
- **모델별 주간 한도**(Claude만, 예: `fable ░░░ 1%`): statusLine 입력에는 없어서 `/usage`가 쓰는 사용량 API(`/api/oauth/usage`, 문서화 안 됨)를
  Claude 로그인 토큰(macOS 키체인 / `~/.claude/.credentials.json`)으로 직접 조회해 `limits[]`의 `weekly_scoped` 항목을 표시한다.
  60초 캐시(`~/.claude/cache/agent-system-usage.json`, 토큰은 저장 안 함), 실패하면 이 항목만 빠진다.
  끄려면 `AGENT_SYSTEM_STATUSLINE_NO_USAGE=1`.

## sync-ai (멀티 AI 설정 동기화)

공통 마스터(`~/.agents/mcp.json`, `~/.agents/skills/`)와 Claude 플러그인 스킬을 **Antigravity(Gemini) · Claude Code · Codex(GPT)** 3개 플랫폼에 한 번에 동기화한다.

설치 (머신당 1회):
```bash
./setup-sync-ai.sh
```

사용:
- 터미널: `sync-ai` — 워크스페이스를 매번 묻는다(1 전역만, 2 경로 입력, 3번부터 저장된 경로). `--workspace <경로>`·`--no-workspace`를 주면 묻지 않는다.
- 채팅창: `/sync-ai` (또는 `/agent-system:sync-ai`)
- 저장된 워크스페이스 목록은 `~/.agents/sync-ai.json`에 `{"workspaces": ["~/path/to/workspace"]}` 형태로 둔다.
- 워크스페이스 전용 스킬(`<워크스페이스>/.claude/skills/<이름>/`)은 `<워크스페이스>/.agents/skills/`에 링크된다(Antigravity·Codex용).
