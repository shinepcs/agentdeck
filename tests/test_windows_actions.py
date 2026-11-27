import os
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

import pomodoro


@unittest.skipUnless(os.name == 'nt', 'Windows actions')
class WindowsActionTests(unittest.TestCase):
    def test_hook_uses_agent_pid_instead_of_temporary_shell(self):
        spec = importlib.util.spec_from_file_location('agent_hook', Path(__file__).parents[1] / 'hooks/agent_hook.py')
        hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hook)
        processes = {101: (202, 'cmd.exe'), 202: (303, 'codex.exe'), 303: (0, 'windowsterminal.exe')}
        with patch.object(hook, '_win_procs', return_value=processes), \
             patch.object(hook.os, 'getppid', return_value=101), \
             patch.object(hook, '_project', return_value='test'):
            record = hook._base('codex', 'test-session', 'D:/test')
        self.assertEqual(record['pid'], 202)

    def test_empty_machine_slot_does_not_open_missing_device(self):
        import dashboard
        dash = dashboard.Dashboard.__new__(dashboard.Dashboard)
        dash.device_idx = 0
        with patch.object(dashboard, 'MACHINES', [('This PC', None)]), \
             patch.object(dash, 'render'), patch.object(dash, 'pool', create=True):
            dash.open_device(1)
        self.assertEqual(dash.device_idx, 0)

    def test_timer_completion_uses_windows_sound(self):
        with patch('winsound.MessageBeep') as beep:
            pomodoro.notify_done(25)
        beep.assert_called_once()


if __name__ == '__main__':
    unittest.main()
