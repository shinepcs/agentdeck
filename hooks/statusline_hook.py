"""Capture Claude Code's documented rate_limits, preserving an existing status line."""
from __future__ import annotations

import base64
import json
from pathlib import Path
import subprocess
import sys
import time

if __name__ == '__main__':
    from statusline_tee import save
else:
    from hooks.statusline_tee import save


def capture(data: dict, path: Path | None = None) -> None:
    limits = data.get('rate_limits') or {}
    if not isinstance(limits, dict) or not any(
        isinstance(limits.get(key), dict) and isinstance(limits[key].get('used_percentage'), (int, float))
        for key in ('five_hour', 'seven_day')
    ):
        return  # The first render before an API response must not erase the last quota.
    data = json.dumps({'rate_limits': limits, 'updated_at': time.time()}).encode('utf-8')
    save(data, str(path) if path is not None else None)


def main() -> int:
    payload = sys.stdin.buffer.read()
    try:
        capture(json.loads(payload))
    except (OSError, ValueError, TypeError, AttributeError):
        pass  # Capturing data must never interrupt the user's existing status line.
    previous = json.loads(base64.b64decode(sys.argv[1])) if len(sys.argv) > 1 else None
    if previous and previous.get('command'):
        return subprocess.run(previous['command'], shell=True, input=payload).returncode
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
