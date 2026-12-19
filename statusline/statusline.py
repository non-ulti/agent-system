#!/usr/bin/env python3
"""agent-system custom statusLine renderer (stdlib only).

Claude Code와 Antigravity CLI(agy)가 같은 스크립트를 쓴다. 둘 다 stdin으로
JSON을 넘기는데 형식이 조금 달라서 필드를 골라 읽는다:
- 한도: Claude는 rate_limits(five_hour/seven_day), agy는 quota(gemini-5h/gemini-weekly/3p-*)
- 비용: Claude는 cost.total_cost_usd, agy는 cost.total_usd
- effort: Claude는 effort.level, agy는 model.effort (display_name 끝에 "(High)"가 붙어 옴)
"""

import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime

# --- 설정 상수 (언제든 조정 가능) ---
BAR_WIDTH = 20
ORANGE_THRESHOLD = 50  # 이 % 이상이면 주황
RED_THRESHOLD = 80     # 이 % 이상이면 빨강
GIT_TIMEOUT_SECS = 2   # branch_from_git 의 git 호출 타임아웃
WEEK_BAR_WIDTH = 10    # 주간 한도 막대 칸 수 (둘째 줄 길이 때문에 ctx 막대보다 짧게)

# 256-color ANSI (주황은 16색에 없어 256색 사용)
GREEN = "\033[38;5;40m"
ORANGE = "\033[38;5;208m"
RED = "\033[38;5;196m"
DIM = "\033[2m"
RESET = "\033[0m"

# 윗줄 항목 강조색 (기본값 — 취향에 맞게 조정)
BR_COLOR = "\033[36m"          # 브랜치: cyan
MODEL_COLOR = "\033[38;5;75m"  # 모델: blue
EFFORT_COLOR = "\033[38;5;245m"  # effort: grey
COST_COLOR = DIM               # 비용: dim

SEP = f"{DIM} · {RESET}"

# rate_limits 창 키 -> (표시 이름, 막대 칸 수). 5시간 창과 7일(주간) 창.
# 막대 칸 수 0 이면 막대 없이 `이름(N% · 남은시간 left)` 텍스트로 표시한다.
RATE_LIMIT_WINDOWS = (("five_hour", "usage", 0), ("seven_day", "week", WEEK_BAR_WIDTH))

# --- 모델별 주간 한도 (예: Fable 전용) ---
# Claude Code가 statusLine에 넘기는 rate_limits에는 모델별 주간 한도가 없어서,
# /usage 화면이 쓰는 사용량 API를 직접 조회한다. 문서화되지 않은 API라 응답이
# 바뀌면 조용히 빠지고(표시 안 함) 나머지 상태바는 그대로 나온다.
USAGE_URL = "https://api.anthropic.com/api/oauth/usage"
USAGE_CACHE_PATH = os.path.expanduser("~/.claude/cache/agent-system-usage.json")
USAGE_CACHE_TTL_SECS = 60   # 이 시간 안에는 캐시만 읽고 API를 부르지 않는다 (실패도 캐시)
USAGE_TIMEOUT_SECS = 2      # 상태바가 멈추지 않도록 짧게
KEYCHAIN_SERVICE = "Claude Code-credentials"           # macOS
CREDENTIALS_FILE = os.path.expanduser("~/.claude/.credentials.json")  # Linux 등


def format_tokens(n):
    """토큰 수를 축약 문자열로. None -> '—'."""
    if n is None:
        return "—"
    n = int(n)
    if n >= 1_000_000:
        s = f"{n / 1_000_000:.1f}M"
    elif n >= 1000:
        s = f"{n / 1000:.1f}k"
    else:
        return str(n)
    return s.replace(".0M", "M").replace(".0k", "k")


def format_reset(resets_at):
    """resets_at(epoch 초 또는 ISO-8601 문자열) -> 남은 시간 축약 문자열. None/파싱 실패 -> None."""
    if resets_at is None:
        return None
    if isinstance(resets_at, str):
        resets_at = parse_iso_epoch(resets_at)
        if resets_at is None:
            return None
    try:
        remaining = int(resets_at) - int(time.time())
    except (TypeError, ValueError):
        return None
    return format_duration(remaining)


def format_duration(remaining):
    """남은 초 -> 축약 문자열. 0 이하 -> 'now'. 숫자가 아니면 None."""
    try:
        remaining = int(remaining)
    except (TypeError, ValueError):
        return None
    if remaining <= 0:
        return "now"
    h, m = divmod(remaining // 60, 60)
    d, h = divmod(h, 24)
    if d:
        return f"{d}d{h}h"
    if h:
        return f"{h}h{m:02d}m"
    if m:
        return f"{m}m"
    return "<1m"


def bar_fill(pct, width=BAR_WIDTH):
    """채울 칸 수. [0, width]로 클램프."""
    try:
        p = float(pct)
    except (TypeError, ValueError):
        p = 0.0
    filled = round(p / 100 * width)
    return max(0, min(width, filled))


def pick_color(pct):
    """사용 %에 따른 단색. <50 초록 / <80 주황 / 그 이상 빨강."""
    try:
        p = float(pct)
    except (TypeError, ValueError):
        p = 0.0
    if p < ORANGE_THRESHOLD:
        return GREEN
    if p < RED_THRESHOLD:
        return ORANGE
    return RED


def make_bar(pct, width=BAR_WIDTH):
    """색이 입혀진 막대 문자열 (기본 width=BAR_WIDTH 칸)."""
    fill = bar_fill(pct, width)
    color = pick_color(pct)
    return f"{color}{'█' * fill}{'░' * (width - fill)}{RESET}"


def branch_from_worktree(data):
    ws = data.get("workspace")
    return ws.get("git_worktree") if isinstance(ws, dict) else None


def branch_from_git(cwd):
    if not cwd:
        return None
    try:
        out = subprocess.run(
            ["git", "-C", cwd, "branch", "--show-current"],
            capture_output=True, text=True, timeout=GIT_TIMEOUT_SECS,
        )
    except Exception:
        return None
    branch = out.stdout.strip()
    return branch or None


def resolve_branch(data):
    ws = data.get("workspace")
    cwd = (ws.get("current_dir") if isinstance(ws, dict) else None) or data.get("cwd")
    return branch_from_worktree(data) or branch_from_git(cwd)


def resolve_model_and_effort(data):
    """(모델 표시명, effort). agy는 display_name 끝에 '(High)'처럼 effort가 붙어
    오므로 effort와 같으면 떼어 내 중복을 피한다."""
    model = data.get("model")
    if not isinstance(model, dict):
        return None, None
    name = model.get("display_name") or model.get("id")
    effort = model.get("effort")
    if not effort and isinstance(data.get("effort"), dict):
        effort = data["effort"].get("level")
    if name and effort:
        stripped = re.sub(r"\s*\(" + re.escape(str(effort)) + r"\)\s*$", "",
                          str(name), flags=re.IGNORECASE).strip()
        name = stripped or name
    return (str(name) if name else None), (str(effort) if effort else None)


def resolve_cost(data):
    cost = data.get("cost")
    if not isinstance(cost, dict):
        return None
    val = cost.get("total_cost_usd")
    if val is None:
        val = cost.get("total_usd")
    return float(val) if isinstance(val, (int, float)) else None


def quota_windows(quota, model_name):
    """agy quota -> [(표시 이름, 사용 %, 남은 시간 문자열, 막대 칸 수)].
    5시간 창은 막대 없이(칸 수 0), 주간 창은 막대로. Gemini 모델을 쓰는 중이면
    한 번도 안 쓴(100% 남은) 3p-* 묶음은 줄 길이를 위해 생략한다."""
    if not isinstance(quota, dict):
        return []
    gemini = not model_name or "gemini" in model_name.lower()
    out = []
    for key, info in quota.items():
        if not isinstance(info, dict) or info.get("disabled"):
            continue
        rem = info.get("remaining_fraction")
        if not isinstance(rem, (int, float)):
            continue
        k = str(key).lower()
        if gemini and k.startswith("3p-") and rem >= 1.0:
            continue
        if k in ("gemini-5h", "5h", "five_hour"):
            order, name, width = 0, "usage", 0
        elif k in ("gemini-weekly", "weekly", "seven_day"):
            order, name, width = 1, "week", WEEK_BAR_WIDTH
        else:
            order = 2
            name = re.sub(r"[-_](weekly|quota|limit)$", "", re.sub(r"^gemini[-_]", "", k)) or k
            width = 0 if ("5h" in k or "five_hour" in k) else WEEK_BAR_WIDTH
        if info.get("reset_in_seconds") is not None:
            reset = format_duration(info["reset_in_seconds"])
        else:
            reset = format_reset(info.get("reset_time"))
        used = max(0.0, min(100.0, (1.0 - float(rem)) * 100.0))
        out.append((order, k, name, used, reset, width))
    out.sort(key=lambda w: (w[0], w[1]))
    return [(name, used, reset, width) for _, _, name, used, reset, width in out]


def parse_iso_epoch(value):
    """ISO-8601 문자열 -> epoch 초. 실패 시 None."""
    if not value:
        return None
    try:
        return int(datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp())
    except (TypeError, ValueError):
        return None


def extract_scoped_limits(usage):
    """사용량 API 응답 -> [{"name", "percent", "resets_at"}]. limits[] 중
    kind == "weekly_scoped"(모델별 주간 한도)만 고른다. 형식이 다르면 []."""
    out = []
    if not isinstance(usage, dict):
        return out
    for item in usage.get("limits") or []:
        if not isinstance(item, dict) or item.get("kind") != "weekly_scoped":
            continue
        pct = item.get("percent")
        if not isinstance(pct, (int, float)):
            continue
        scope = item.get("scope") or {}
        model = scope.get("model") if isinstance(scope, dict) else None
        name = (model or {}).get("display_name") or item.get("scope_key")
        if not name:
            continue
        out.append({"name": str(name), "percent": pct,
                    "resets_at": parse_iso_epoch(item.get("resets_at"))})
    return out


def read_oauth_token():
    """Claude Code 로그인 토큰. macOS는 키체인, 그 외는 credentials 파일.
    만료됐거나 없으면 None (갱신은 Claude Code에 맡긴다)."""
    raw = None
    if sys.platform == "darwin":
        try:
            raw = subprocess.run(
                ["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-w"],
                capture_output=True, text=True, timeout=USAGE_TIMEOUT_SECS,
            ).stdout.strip()
        except Exception:
            raw = None
    if not raw:
        try:
            with open(CREDENTIALS_FILE) as f:
                raw = f.read()
        except OSError:
            return None
    try:
        oauth = json.loads(raw).get("claudeAiOauth") or {}
    except (ValueError, AttributeError):
        return None
    expires_ms = oauth.get("expiresAt")
    if isinstance(expires_ms, (int, float)) and expires_ms / 1000 <= time.time():
        return None
    return oauth.get("accessToken") or None


def fetch_usage(token):
    req = urllib.request.Request(USAGE_URL, headers={
        "Authorization": "Bearer " + token,
        "anthropic-beta": "oauth-2025-04-20",
        "User-Agent": "agent-system-statusline",
    })
    with urllib.request.urlopen(req, timeout=USAGE_TIMEOUT_SECS) as r:
        return json.load(r)


def _read_cache(path):
    try:
        with open(path) as f:
            cache = json.load(f)
        return cache if isinstance(cache, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_cache(path, cache):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(cache, f)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except OSError:
        pass


def load_scoped_limits(path=USAGE_CACHE_PATH, now=None,
                       token_reader=read_oauth_token, fetcher=fetch_usage):
    """캐시가 TTL 안이면 캐시를, 아니면 API를 조회해 캐시한다. 조회에 실패하면
    직전 값을 유지한 채 시각만 갱신해서 TTL 동안 재시도하지 않는다.
    리셋 시각이 지난 항목은 버린다. 토큰은 캐시에 쓰지 않는다."""
    now = time.time() if now is None else now
    cache = _read_cache(path)
    limits = cache.get("limits") if isinstance(cache.get("limits"), list) else []
    fetched_at = cache.get("fetched_at")
    if not isinstance(fetched_at, (int, float)) or now - fetched_at >= USAGE_CACHE_TTL_SECS:
        try:
            token = token_reader()
            if token:
                limits = extract_scoped_limits(fetcher(token))
        except Exception:
            pass
        _write_cache(path, {"fetched_at": now, "limits": limits})
    return [l for l in limits if isinstance(l, dict)
            and not (isinstance(l.get("resets_at"), (int, float)) and l["resets_at"] <= now)]


def _c(color, text):
    return f"{color}{text}{RESET}"


def render(data, scoped_limits=None):
    """파싱된 dict -> 최대 2줄 문자열. 사용 가능한 칸만 ` · `로 잇고,
    빈 줄은 만들지 않는다. scoped_limits는 load_scoped_limits() 결과
    (모델별 주간 한도)로, 주간 막대 뒤에 같은 모양으로 붙인다."""
    if not isinstance(data, dict):
        data = {}

    cw = data.get("context_window") or {}

    seg1 = []
    branch = resolve_branch(data)
    if branch:
        seg1.append(_c(BR_COLOR, branch))
    model, effort = resolve_model_and_effort(data)
    if model:
        seg1.append(_c(MODEL_COLOR, model))
    if effort:
        seg1.append(_c(EFFORT_COLOR, effort))
    cost = resolve_cost(data)
    if cost is not None:
        seg1.append(_c(COST_COLOR, f"${cost:.3f}"))
    if cw:  # context_window 키가 있으면 토큰 표시 (값 없으면 — 로)
        toks = f"↑{format_tokens(cw.get('total_input_tokens'))} " \
               f"↓{format_tokens(cw.get('total_output_tokens'))}"
        seg1.append(_c(DIM, toks))

    seg2 = []
    pct = cw.get("used_percentage")
    if pct is not None:
        size = cw.get("context_window_size")
        size_str = f" {_c(DIM, '/ ' + format_tokens(size))}" if size else ""
        seg2.append(
            f"{_c(DIM, 'ctx')} {make_bar(pct)} "
            f"{_c(pick_color(pct), str(round(pct)) + '%')}{size_str}"
        )
    rate_limits = data.get("rate_limits") or {}
    windows = []  # (표시 이름, 사용 %, 남은 시간, 막대 칸 수)
    for key, name, width in RATE_LIMIT_WINDOWS:
        window = rate_limits.get(key) or {}
        rl = window.get("used_percentage")
        if rl is None:
            continue
        windows.append((name, rl, format_reset(window.get("resets_at")), width))
    windows += quota_windows(data.get("quota"), model)
    for name, rl, reset, width in windows:
        if width:
            reset_str = f" {_c(DIM, '(' + reset + ' left)')}" if reset else ""
            seg2.append(
                f"{_c(DIM, name)} {make_bar(rl, width)} "
                f"{_c(pick_color(rl), str(round(rl)) + '%')}{reset_str}"
            )
            continue
        label = f"{name}({round(rl)}% · {reset} left)" if reset else f"{name}({round(rl)}%)"
        seg2.append(_c(DIM, label))

    # 모델별 주간 한도: 리셋 시각이 주간(전체)과 같으면 줄 길이를 위해 생략
    week_reset = (rate_limits.get("seven_day") or {}).get("resets_at")
    for lim in scoped_limits or []:
        pct = lim.get("percent")
        if pct is None:
            continue
        resets_at = lim.get("resets_at")
        same = (isinstance(week_reset, (int, float)) and isinstance(resets_at, (int, float))
                and abs(week_reset - resets_at) < 120)
        reset = None if same else format_reset(resets_at)
        reset_str = f" {_c(DIM, '(' + reset + ' left)')}" if reset else ""
        seg2.append(
            f"{_c(DIM, str(lim.get('name', '')).lower())} {make_bar(pct, WEEK_BAR_WIDTH)} "
            f"{_c(pick_color(pct), str(round(pct)) + '%')}{reset_str}"
        )

    lines = []
    if seg1:
        lines.append(SEP.join(seg1))
    if seg2:
        lines.append(SEP.join(seg2))
    return "\n".join(lines)


def main():
    data = {}
    try:
        raw = sys.stdin.read()
        if raw.strip():
            data = json.loads(raw)
    except Exception:
        data = {}
    scoped = []
    # rate_limits가 있을 때(= claude.ai 구독 로그인)만 사용량 API를 조회한다.
    # AGENT_SYSTEM_STATUSLINE_NO_USAGE=1 이면 조회하지 않는다(테스트·끄기용).
    if (isinstance(data, dict) and data.get("rate_limits")
            and os.environ.get("AGENT_SYSTEM_STATUSLINE_NO_USAGE") != "1"):
        try:
            scoped = load_scoped_limits()
        except Exception:
            scoped = []
    try:
        out = render(data, scoped)
    except Exception:
        out = ""
        if isinstance(data, dict):
            out = (data.get("model") or {}).get("display_name") or ""
    if out:
        sys.stdout.write(out + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
