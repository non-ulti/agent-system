#!/usr/bin/env python3
"""agent-system 상태바 설치기 (stdlib only). setup-statusline.sh가 호출한다.

스크립트는 먼저 고정 위치 ~/.agent-system/statusline/statusline.py에 **복사**하고,
각 도구는 그 복사본을 가리킨다. 저장소 브랜치를 바꾸거나 플러그인 캐시(버전별
폴더)가 정리돼도 상태바가 깨지지 않게 하기 위해서다. 새 버전은 설치를 다시 돌릴 때 반영된다.

설치 대상 (설정 폴더가 있는 도구만):
- Claude Code  : ~/.claude/statusline.py -> statusline.py 심링크, settings.json의 statusLine
- Antigravity  : ~/.gemini/antigravity-cli/statusline.py 심링크, settings.json의 statusLine
- Codex        : 사용자 스크립트를 실행하지 않으므로 config.toml [tui] status_line에
                 비슷한 내장 항목 목록을 넣는다
Claude는 폴더가 없어도 만든다(이 플러그인의 기본 대상). 바꾸는 파일은 모두 먼저
각 도구의 backups/ 폴더에 시각을 붙여 백업한다.
"""

import json
import os
import re
import shutil
import sys
import time

CODEX_STATUS_ITEMS = [
    "git-branch",
    "model-with-reasoning",
    "context-used",
    "five-hour-limit",
    "weekly-limit",
    "used-tokens",
]


def _stamp():
    return time.strftime("%Y%m%d%H%M%S")


def backup(path, backup_dir):
    """path가 실제 파일이면 backup_dir에 복사하고 복사본 경로를 돌려준다."""
    if not os.path.isfile(path) or os.path.islink(path):
        return None
    os.makedirs(backup_dir, exist_ok=True)
    dest = os.path.join(backup_dir, f"{os.path.basename(path)}.bak.{_stamp()}")
    shutil.copy2(path, dest)
    return dest


def install_stable_copy(src, home):
    """src를 ~/.agent-system/statusline/statusline.py로 복사(원자적 교체)하고 그 경로를 돌려준다."""
    dest_dir = os.path.join(home, ".agent-system", "statusline")
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, "statusline.py")
    tmp = dest + ".tmp"
    shutil.copyfile(src, tmp)
    os.chmod(tmp, 0o755)
    os.replace(tmp, dest)
    return dest


def link_script(src, dest, backup_dir):
    """dest를 src로의 심링크로 만든다. 기존에 직접 만든 스크립트가 있으면 백업."""
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    backup(dest, backup_dir)
    if os.path.lexists(dest):
        os.remove(dest)
    os.symlink(src, dest)


def merge_json_status_line(path, value, backup_dir):
    """settings.json의 statusLine만 value로 바꾼다. 이미 같으면 아무것도 하지 않는다.
    파일이 있는데 JSON 객체로 읽히지 않으면(주석·문법 오류) 다른 설정을 날리지 않도록
    덮어쓰지 않고 RuntimeError를 낸다."""
    try:
        with open(path) as f:
            data = json.load(f)
    except FileNotFoundError:
        data = {}
    except ValueError as e:
        raise RuntimeError(f"{path}를 JSON으로 읽을 수 없어 건드리지 않았습니다: {e}")
    if not isinstance(data, dict):
        raise RuntimeError(f"{path}가 JSON 객체가 아니라 건드리지 않았습니다")
    if data.get("statusLine") == value:
        return
    backup(path, backup_dir)
    data["statusLine"] = value
    with open(path, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


def install_script_tool(src, tool_dir, status_line):
    """스크립트를 쓰는 도구(Claude·Antigravity) 하나에 설치. 설정을 먼저 확인해서,
    읽을 수 없으면 심링크도 건드리지 않는다."""
    os.makedirs(tool_dir, exist_ok=True)
    backups = os.path.join(tool_dir, "backups")
    merge_json_status_line(os.path.join(tool_dir, "settings.json"), status_line, backups)
    link_script(src, os.path.join(tool_dir, "statusline.py"), backups)


def set_codex_status_line(text, items):
    """config.toml 텍스트의 [tui] status_line을 items로 바꾼 새 텍스트.
    [tui] 표가 없으면 끝에 추가하고, 다른 표와 키는 건드리지 않는다."""
    line = "status_line = [" + ", ".join(json.dumps(i) for i in items) + "]"
    header = re.search(r"(?m)^\[tui\][ \t]*(#.*)?$", text)
    if not header:
        sep = "" if text == "" or text.endswith("\n\n") else ("\n" if text.endswith("\n") else "\n\n")
        return f"{text}{sep}[tui]\n{line}\n"
    start = header.end()
    nxt = re.search(r"(?m)^[ \t]*\[", text[start:])
    end = start + nxt.start() if nxt else len(text)
    body = text[start:end]
    pat = re.compile(r"(?ms)^[ \t]*status_line[ \t]*=[ \t]*\[.*?\][ \t]*(#[^\n]*)?$")
    if pat.search(body):
        body = pat.sub(line, body, count=1)
    else:
        body = "\n" + line + body  # [tui] 바로 아래 줄에 넣는다
    return text[:start] + body + text[end:]


def install_codex(codex_dir):
    path = os.path.join(codex_dir, "config.toml")
    try:
        with open(path) as f:
            old = f.read()
    except FileNotFoundError:
        old = ""
    new = set_codex_status_line(old, CODEX_STATUS_ITEMS)
    try:
        import tomllib
        tomllib.loads(new)
    except ImportError:
        pass  # 3.11 미만: 검증 생략
    except Exception as e:  # 깨진 결과는 쓰지 않는다
        raise RuntimeError(f"config.toml 수정 결과가 올바른 TOML이 아니라 건드리지 않았습니다: {e}")
    if new != old:  # 이미 같으면 백업도 쓰기도 하지 않는다
        backup(path, os.path.join(codex_dir, "backups"))
        with open(path, "w") as f:
            f.write(new)
    return path


def main(src):
    home = os.path.expanduser("~")
    src = install_stable_copy(src, home)  # 이후 모든 심링크는 이 고정 복사본을 가리킨다
    agy = os.path.join(home, ".gemini", "antigravity-cli")
    codex = os.path.join(home, ".codex")
    targets = [("Claude Code", os.path.join(home, ".claude"),
                {"type": "command", "command": "~/.claude/statusline.py"})]
    if os.path.isdir(agy):
        targets.append(("Antigravity", agy, {"type": "command", "enabled": True,
                                             "command": "~/.gemini/antigravity-cli/statusline.py"}))
    done, failed = [], []
    for name, tool_dir, status_line in targets:
        try:
            install_script_tool(src, tool_dir, status_line)
            done.append(f"  {name}: 심링크 {os.path.join(tool_dir, 'statusline.py')} -> {src}\n"
                        f"  {' ' * len(name)}  설정   {os.path.join(tool_dir, 'settings.json')} (statusLine 키)")
        except RuntimeError as e:
            failed.append(f"! {name}: {e}")
    if os.path.isdir(codex):
        try:
            done.append(f"  Codex: {install_codex(codex)} [tui] status_line = 내장 항목 "
                        f"{len(CODEX_STATUS_ITEMS)}개 (사용자 스크립트 미지원이라 모양은 다름)")
        except RuntimeError as e:
            failed.append(f"! Codex: {e}")

    if done:
        print("✓ statusLine 설치 완료. 각 도구의 새 세션 또는 재시작에서 반영됩니다.")
        print("\n".join(done))
    skipped = [n for n, d in (("Antigravity", agy), ("Codex", codex)) if not os.path.isdir(d)]
    if skipped:
        print(f"  건너뜀(설치 안 됨): {', '.join(skipped)}")
    for msg in failed:
        print(msg, file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(os.path.abspath(sys.argv[1])))
