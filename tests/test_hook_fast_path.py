"""도구 호출 훅은 이미 기록한 세션의 창·프로젝트를 다시 찾지 않는다 (에이전트가 훅을 기다린다)."""

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))
import agent_hook  # noqa: E402

FULL = {"id": "claude-code-s", "cwd": "/a", "project": "a", "pid": 7, "app_pid": 9, "updated": 1.0}


class FastPathTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(patch.stopall)
        patch.object(agent_hook, "DIR", self.dir).start()
        self.base = patch.object(agent_hook, "_base", side_effect=lambda a, s, cwd: dict(FULL, cwd=cwd)).start()

    def fire(self, event, cwd="/a", **extra):
        payload = json.dumps({"hook_event_name": event, "session_id": "s", "cwd": cwd, **extra})
        with patch.object(sys, "stdin", io.StringIO(payload)):
            agent_hook.claude()
        return json.loads(Path(self.dir, "claude-code-s.json").read_text())

    def test_tool_events_reuse_the_record(self):
        self.fire("UserPromptSubmit")
        self.fire("PermissionRequest")
        calls = self.base.call_count
        rec = self.fire("PostToolUse")
        self.assertEqual(self.base.call_count, calls)
        self.assertEqual((rec["status"], rec["event"], rec["pid"], rec["app_pid"], rec["project"]),
                         ("working", "PostToolUse", 7, 9, "a"))
        self.assertGreater(rec["updated"], 1.0)

    def test_full_lookup_when_new_moved_or_prompted(self):
        self.fire("PreToolUse")  # 기록 없음
        self.fire("PreToolUse", cwd="/b")  # 폴더 바뀜
        self.fire("UserPromptSubmit", cwd="/b")  # 세션을 다시 열었을 수 있음
        self.assertEqual(self.base.call_count, 3)

    def test_broken_record_falls_back(self):
        Path(self.dir, "claude-code-s.json").write_text("{")
        self.assertEqual(self.fire("PreToolUse")["pid"], 7)


if __name__ == "__main__":
    unittest.main()
