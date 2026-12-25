#!/usr/bin/env python3
"""에이전트 상태 훅 설치/제거 (훅 방식: VS Code·Cursor·터미널 등 어디서 돌든 상태 수집).

  python3 scripts/install-hooks.py            # Claude Code 훅 설치
  python3 scripts/install-hooks.py --codex    # + Codex notify 연결 (기존 notify 는 이어서 실행되도록 감쌈)
  python3 scripts/install-hooks.py --uninstall
  python3 scripts/install-hooks.py --settings /tmp/x.json   # 다른 설정 파일에 (시험용)

기존 훅은 건드리지 않고 우리 항목만 추가/제거한다. 바꾸기 전에 .bak-agentdeck 백업을 만든다.

Windows: Claude Code 는 Git Bash 가 있으면 bash 로, 없으면 PowerShell 로 훅 명령을 실행한다.
셸마다 따옴표 해석이 달라 `"python.exe" "hook.py" claude` 같은 한 줄 명령은 PowerShell 에서 깨진다(구문 오류 →
모든 도구 실행이 막힘). 그래서 Windows 에선 셸을 거치지 않는 command(프로그램) + args(인자) 형식으로 적는다.
"""

from __future__ import annotations

import base64
import json
import os
import re
import shutil
import sys
import time
import tomllib
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import platform_compat  # noqa: E402
from i18n import t  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOK = os.path.join(ROOT, "hooks", "agent_hook.py")
if platform_compat.IS_WINDOWS:  # 경로는 / 로 (Git Bash · PowerShell · Python 모두 읽는다)
    HOOK = HOOK.replace("\\", "/")
PY = platform_compat.python_cmd()  # macOS: python3 / Windows: 실제 Python 경로
CLAUDE_CMD = f'python3 "{HOOK}" claude'
CLAUDE_SETTINGS = os.path.expanduser("~/.claude/settings.json")
if "--settings" in sys.argv:
    CLAUDE_SETTINGS = os.path.abspath(sys.argv[sys.argv.index("--settings") + 1])
CODEX_CONFIG = os.path.expanduser("~/.codex/config.toml")
EVENTS = {  # 이벤트 → matcher (도구 이벤트만 "*")
    "SessionStart": None, "UserPromptSubmit": None, "PreToolUse": "*", "PostToolUse": "*",
    "PermissionRequest": "*", "Notification": None, "Stop": None, "StopFailure": None, "SessionEnd": None,
}


def hook_command() -> dict:
    """훅 한 개. macOS · Linux 는 원래 한 줄 명령, Windows 는 셸을 거치지 않는 프로그램 + 인자."""
    if platform_compat.IS_WINDOWS:
        return {"type": "command", "command": PY[0], "args": [HOOK, "claude"], "timeout": 5}
    return {"type": "command", "command": CLAUDE_CMD, "timeout": 5}


def backup(path: str) -> None:
    if os.path.exists(path):
        target = path + '.bak-agentdeck'
        if os.path.exists(target):
            target += f'-{time.time_ns()}'
        shutil.copy2(path, target)


def is_ours(entry: dict) -> bool:
    return any("agent_hook.py" in " ".join([h.get("command") or "", *map(str, h.get("args") or [])])
               for h in entry.get("hooks", []))


def drop_statusline(current: dict | None) -> dict | None:
    """예전 버전이 넣은 Claude 한도 수집용 statusLine 을 걷어 내고 원래 설정(없으면 None)을 돌려준다."""
    command = ((current or {}).get("command") or "").strip()
    if "statusline_hook.py" in command:
        try:
            return json.loads(base64.b64decode(command.rsplit(" ", 1)[-1], validate=True))
        except ValueError:
            return None  # 이어서 실행할 원래 명령이 없다
    if command.rstrip("\"'").endswith(("statusline_tee.py", "statusline-tee.sh")):
        return None
    if "statusline_tee.py" in command or "statusline-tee.sh" in command:  # 뒤에 다른 명령을 직접 이어 붙인 것
        print(t("statusLine 에서 agentdeck 래퍼 부분을 직접 지워 주세요:", "Remove the agentdeck wrapper from statusLine by hand:"),
              command)
    return current


def claude(install: bool) -> None:
    data = json.loads(Path(CLAUDE_SETTINGS).read_text(encoding="utf-8")) if os.path.exists(CLAUDE_SETTINGS) else {}
    if "statusLine" in data:
        previous = drop_statusline(data["statusLine"])
        if previous:
            data["statusLine"] = previous
        else:
            data.pop("statusLine")
    hooks = data.setdefault("hooks", {})
    for ev, matcher in EVENTS.items():
        arr = [e for e in hooks.get(ev, []) if not is_ours(e)]  # 우리 것 제거 (재설치 시 중복 방지)
        if install:
            entry = {"hooks": [hook_command()]}
            if matcher:
                entry = {"matcher": matcher, **entry}
            arr.append(entry)
        if arr:
            hooks[ev] = arr
        else:
            hooks.pop(ev, None)
    if not hooks:
        data.pop('hooks', None)
    backup(CLAUDE_SETTINGS)
    os.makedirs(os.path.dirname(CLAUDE_SETTINGS), exist_ok=True)
    with open(CLAUDE_SETTINGS, "w", encoding="utf-8") as fp:
        json.dump(data, fp, indent=2, ensure_ascii=False)
    print(t("설치" if install else "제거", "Installed" if install else "Removed"), t("Claude Code 훅:", "Claude Code hooks:"), CLAUDE_SETTINGS)


def codex(install: bool) -> None:
    if not os.path.exists(CODEX_CONFIG):
        print(t("Codex 설정 없음:", "No Codex config:"), CODEX_CONFIG)
        return
    text = Path(CODEX_CONFIG).read_text(encoding='utf-8')
    m = re.search(r"^notify[ \t]*=[ \t]*(\[.*?\])[ \t]*(?:#[^\r\n]*)?$", text, re.M | re.S)
    current = tomllib.loads(text).get('notify')
    if current is not None and not m:
        raise ValueError('Cannot locate the existing notify setting safely')
    ours = [sys.executable if platform_compat.IS_WINDOWS else "python3", HOOK, "codex", "--"]
    if current and len(current) >= 4 and current[1].endswith("agent_hook.py"):
        original = current[4:]  # 이미 우리 래퍼: 원래 명령만 꺼냄
    else:
        original = current or []
    new = (ours + original) if install else original
    if new == (current or []):  # 바뀔 게 없으면 파일을 다시 쓰지 않는다 (서식이 바뀌지 않게)
        print(t("변경 없음", "No change"), "Codex notify:", CODEX_CONFIG)
        return
    line = "notify = " + json.dumps(new, ensure_ascii=False) if new else ""
    if m:
        text = text[:m.start()] + line + text[m.end():]
    elif line:
        text = line + "\n" + text
    tomllib.loads(text)  # Validate before touching the existing config.
    backup(CODEX_CONFIG)
    Path(CODEX_CONFIG).write_text(text, encoding='utf-8')
    print(t("설치" if install else "제거", "Installed" if install else "Removed"), "Codex notify:", CODEX_CONFIG,
          f'(preserved {len(original)} existing command arguments)')


if __name__ == "__main__":
    uninstall = "--uninstall" in sys.argv
    claude(not uninstall)
    if "--codex" in sys.argv or uninstall:
        codex(not uninstall)
