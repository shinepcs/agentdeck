import base64
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('install_hooks', Path(__file__).parents[1] / 'scripts/install-hooks.py')
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class HookInstallTests(unittest.TestCase):
    def test_legacy_quota_statusline_is_removed_on_install_and_uninstall(self):
        original = {'type': 'command', 'command': 'existing-tool --flag "x y"', 'padding': 2}
        encode = lambda value: base64.b64encode(json.dumps(value).encode('utf-8')).decode('ascii')
        custom = {'type': 'command', 'command': '"/x/statusline-tee.sh" my-statusline'}
        cases = (
            (f'python statusline_hook.py {encode(original)}', original),
            (f'python statusline_hook.py {encode(None)}', None),
            ('C:/x/python.exe C:/x/hooks/statusline_tee.py', None),
            ('"/x/statusline-tee.sh"', None),
            (custom['command'], custom),  # 직접 이어 붙인 명령은 지우지 않는다
            ('my-statusline', {'type': 'command', 'command': 'my-statusline'}),
        )
        for command, expected in cases:
            for install in (True, False):
                with self.subTest(command=command, install=install), tempfile.TemporaryDirectory() as temp:
                    path = Path(temp) / 'settings.json'
                    path.write_text(json.dumps({'statusLine': {'type': 'command', 'command': command}}), encoding='utf-8')
                    with patch.object(installer, 'CLAUDE_SETTINGS', str(path)):
                        installer.claude(install)
                    self.assertEqual(json.loads(path.read_text(encoding='utf-8')).get('statusLine'), expected)

    def test_codex_preserves_existing_notify_and_following_section(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'config.toml'
            original = 'notify = ["existing-tool", "한글"]\n\n[windows]\nsandbox = "elevated"\n'
            path.write_text(original, encoding='utf-8')
            with patch.object(installer, 'CODEX_CONFIG', str(path)):
                installer.codex(True)
                parsed = tomllib.loads(path.read_text(encoding='utf-8'))
                self.assertEqual(parsed['windows']['sandbox'], 'elevated')
                self.assertEqual(parsed['notify'][-2:], ['existing-tool', '한글'])
                if os.name == 'nt':
                    self.assertEqual(parsed['notify'][0], sys.executable)
                installer.codex(False)
                self.assertEqual(tomllib.loads(path.read_text(encoding='utf-8'))['notify'], ['existing-tool', '한글'])

    def test_claude_preserves_existing_hooks_and_utf8(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'settings.json'
            existing = {'hooks': {'Stop': [{'hooks': [{'type': 'command', 'command': 'existing-tool'}]}]}, 'label': '한글'}
            path.write_text(json.dumps(existing, ensure_ascii=False), encoding='utf-8')
            with patch.object(installer, 'CLAUDE_SETTINGS', str(path)):
                installer.claude(True)
                parsed = json.loads(path.read_text(encoding='utf-8'))
                self.assertEqual(parsed['label'], '한글')
                self.assertEqual(len(parsed['hooks']['Stop']), 2)
                installer.claude(False)
                self.assertEqual(json.loads(path.read_text(encoding='utf-8')), existing)


if __name__ == '__main__':
    unittest.main()
