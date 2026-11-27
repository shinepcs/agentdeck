import contextlib
import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import hook_agents


class AntigravitySessionsTests(unittest.TestCase):
    def scan(self, running=True):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / '.gemini/antigravity'
            root.mkdir(parents=True)
            db = sqlite3.connect(root / 'conversation_summaries.db')
            db.execute('CREATE TABLE conversation_summaries (conversation_id TEXT, workspace_uris TEXT, '
                       'status TEXT, killed INTEGER, last_modified_time TEXT, '
                       'parent_conversation_id TEXT, step_count INTEGER)')
            now = datetime.now(timezone.utc).isoformat()
            for cid, status, killed, updated, parent, uris in (
                ('active', 'RUNNING', 0, now, '', '["file:///work/My%20Project"]'),
                ('finished', 'IDLE', 0, now, '', '["file:///work/Other"]'),
                ('child', 'RUNNING', 0, now, 'active', '["file:///work/My%20Project"]'),
                ('stale', 'RUNNING', 0, '2020-01-01T00:00:00+00:00', '', '[]'),
                ('killed', 'RUNNING', 1, now, '', '[]'),
                ('broken', 'RUNNING', 0, now, '', 'invalid'),
                ('invalid-uri', 'RUNNING', 0, now, '', '[123]'),
            ):
                db.execute('INSERT INTO conversation_summaries VALUES (?,?,?,?,?,?,?)',
                           (cid, uris, 'CASCADE_RUN_STATUS_' + status, killed, updated, parent, 5))
            db.commit()
            db.close()
            output = io.StringIO()
            process = subprocess.CompletedProcess([], 0, '123 /Applications/Antigravity.app/Contents/MacOS/Antigravity\n' if running else '')
            with patch.dict(os.environ, HOME=temp, USERPROFILE=temp), \
                 patch('sys.platform', 'darwin'), patch('subprocess.run', return_value=process), \
                 contextlib.redirect_stdout(output):
                exec(hook_agents.SCAN, {})
            self.assertTrue((root / 'conversation_summaries.db').exists())
            return json.loads(output.getvalue())

    def test_remote_ide_sessions_join_hook_workspaces(self):
        records = self.scan()
        self.assertEqual(len(records), 3)
        for record in records:
            record['_ssh'] = 'mac'
        with patch.object(hook_agents, '_scan', return_value=records):
            state = hook_agents.state(['mac'])
        project = next(w for w in state.workspaces if w.name.startswith('My Project'))
        self.assertEqual(project.agents, {'A': 2})
        self.assertEqual(project.working, 2)
        self.assertEqual(state.done, 1)
        self.assertFalse(next(r for r in records if r['session'] == 'child')['top'])

    def test_closed_ide_does_not_show_persisted_running_sessions(self):
        self.assertEqual(self.scan(running=False), [])


if __name__ == '__main__':
    unittest.main()
