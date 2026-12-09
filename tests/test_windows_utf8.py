"""Regression: project file encoding is independent of the OS locale."""
import ast
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


class WindowsUtf8Tests(unittest.TestCase):
    def test_text_io_explicit_encoding(self):
        for folder in ('scripts', 'tests', '.github'):
            for path in (ROOT / folder).rglob('*.py'):
                for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                    if not isinstance(node, ast.Call):
                        continue
                    f = node.func
                    is_path = isinstance(f, ast.Attribute) and f.attr in ('read_text', 'write_text')
                    is_open = (isinstance(f, ast.Name) and f.id == 'open' and len(node.args) > 1
                               and isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, str)
                               and 'b' not in node.args[1].value)
                    if is_path or is_open:
                        self.assertIn('encoding', {k.arg for k in node.keywords}, f'{path}:{node.lineno}')

    def test_non_utf8_locale_import_and_probe_help(self):
        env = dict(os.environ, PYTHONUTF8='0', PYTHONIOENCODING='utf-8', PYTHONCOERCECLOCALE='0', LC_ALL='C', LANG='C')
        code = ('import sys,locale;sys.path.insert(0,"scripts");'
                'import site_build,localization_queue;'
                'assert len(site_build.LANGS)==30;'
                'assert "ja" in site_build.BY;'
                'assert sys.flags.utf8_mode==0;'
                'print(locale.getpreferredencoding(False))')
        for args in (['-c', code], ['scripts/localization_queue.py', '--help']):
            p = subprocess.run([sys.executable, '-X', 'utf8=0', *args], cwd=ROOT,
                               env=env, capture_output=True, encoding='utf-8', timeout=30)
            self.assertEqual(p.returncode, 0, p.stderr)

    def test_windows_launchers_force_utf8(self):
        for name in ('BUILD_WINDOWS.cmd', 'NEWS_WINDOWS.cmd', 'AI_ROUTER_WINDOWS.cmd'):
            text = (ROOT / name).read_text(encoding='ascii')
            self.assertIn('set "PYTHONUTF8=1"', text)
            self.assertIn('set "PYTHONIOENCODING=utf-8"', text)
            for line in text.splitlines():
                if line.startswith('python '):
                    self.assertIn('python -X utf8 ', line)

if __name__ == '__main__':
    unittest.main()
