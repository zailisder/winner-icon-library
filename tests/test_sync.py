import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "sync.py"

INGEST = """
from pathlib import Path
import sys
source = Path(sys.argv[1])
value = source.read_text()
icon = Path('icons/ui/menu.svg')
icon.parent.mkdir(parents=True, exist_ok=True)
icon.write_text(value)
Path('catalog.json').write_text(value)
"""

BUILD = """
from pathlib import Path
Path('dist').mkdir(exist_ok=True)
Path('dist/index.html').touch()
Path('dist/result').write_text(Path('catalog.json').read_text())
"""


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.repo = root / 'project'
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self.remote = root / 'upstream.git'
        self.clone = root / 'other'
        self.downloads = root / 'Downloads'
        self.downloads.mkdir()
        self.repo.mkdir()
        self.git('init', '--bare', '-b', 'main', str(self.remote))
        self.git('init', '-b', 'main')
        self.git('config', 'user.name', 'Tester')
        self.git('config', 'user.email', 'test@example.invalid')
        scripts = self.repo / 'tools'
        scripts.mkdir()
        shutil.copyfile(SCRIPT, scripts / 'sync.py')
        (scripts / 'ingest.py').write_text(INGEST)
        (scripts / 'build.py').write_text(BUILD)
        (self.repo / '.gitignore').write_text('inbox/\ndist/\n.winner-*\n')
        (self.repo / 'catalog.json').write_text('initial')
        self.git('add', '.')
        self.git('commit', '-m', 'initial')
        self.git('remote', 'add', 'origin', str(self.remote))
        self.git('push', '-u', 'origin', 'main')
        self.git('clone', str(self.remote), str(self.clone))
        self.git('config', 'user.name', 'Other', cwd=self.clone)
        self.git('config', 'user.email', 'other@example.invalid', cwd=self.clone)

    def git(self, *args, cwd=None):
        return subprocess.check_output(['git', *args], cwd=cwd or self.repo,
                                       stderr=subprocess.PIPE, text=True, env=self.env).strip()

    def run_sync(self, *args, ok=True):
        result = subprocess.run([sys.executable, 'tools/sync.py', *args], cwd=self.repo,
                                capture_output=True, text=True, timeout=30, env=self.env)
        self.assertEqual(result.returncode == 0, ok, result.stderr + result.stdout)

    def edit_remote(self, filename, content):
        (self.clone / filename).write_text(content)
        self.git('add', filename, cwd=self.clone)
        self.git('commit', '-m', 'remote edit', cwd=self.clone)
        self.git('push', cwd=self.clone)

    def test_local_project_svg_and_external_bundles(self):
        (self.repo / 'inbox').mkdir()
        (self.repo / 'inbox/a.svg').write_text('local')
        self.run_sync('--local')
        self.assertEqual((self.repo / 'dist/result').read_text(), 'local')
        (self.downloads / 'unrelated.svg').write_text('unrelated')
        self.run_sync('--local', '--inbox', str(self.downloads))
        self.assertEqual((self.repo / 'catalog.json').read_text(), 'local')
        (self.downloads / 'export.winner.json').write_text('bundle')
        self.run_sync('--local', '--inbox', str(self.downloads))
        self.assertEqual((self.repo / 'dist/result').read_text(), 'bundle')
        self.assertEqual(self.git('rev-list', '--count', 'HEAD'), '1')

    def install_real_tools(self):
        for script in ('ingest.py', 'build.py', 'ai_icons.py'):
            shutil.copyfile(SCRIPT.with_name(script), self.repo / 'tools' / script)
        (self.repo / 'web').mkdir()
        (self.repo / 'web/index.html').write_text('<title>Gallery</title>')
        (self.repo / 'NOTICE.txt').write_text('Fixture icons')
        (self.repo / 'catalog.json').write_text(json.dumps({
            'categories': [{'id': 'general'}, {'id': 'arrows'}], 'icons': []
        }))

    def test_category_folder_in_project_inbox(self):
        self.install_real_tools()
        self.git('add', 'tools', 'catalog.json', 'web', 'NOTICE.txt')
        self.git('commit', '-m', 'install real pipeline')
        self.git('push')
        category = self.repo / 'inbox/arrows'
        category.mkdir(parents=True)
        (category / 'demo.svg').write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
            '<path d="M2 12h16"/></svg>')
        self.run_sync()
        entry, = json.loads((self.repo / 'catalog.json').read_text())['icons']
        self.assertEqual((entry['category'], entry['name']), ('arrows', 'demo'))
        self.assertTrue((self.repo / 'icons/arrows/demo.svg').is_file())
        self.assertFalse((self.repo / 'icons/general/demo.svg').exists())
        self.assertEqual(self.git('show', 'main:icons/arrows/demo.svg', cwd=self.remote),
                         (category / 'demo.svg').read_text())
        self.assertTrue((self.repo / 'dist/winner-icons.zip').is_file())

    def test_empty_inbox_builds_missing_site(self):
        self.install_real_tools()
        self.assertFalse((self.repo / 'dist').exists())
        self.run_sync('--local')
        index = self.repo / 'dist/index.html'
        self.assertTrue(index.is_file())
        index.unlink()
        self.run_sync('--local')
        self.assertTrue(index.is_file())

    def test_sync_publishes_then_pulls_without_replaying_old_download(self):
        self.git('config', 'push.followTags', 'false')
        self.git('config', 'status.showUntrackedFiles', 'no')
        (self.downloads / 'a.winner.json').write_text('export')
        self.run_sync('--inbox', str(self.downloads))
        self.git('pull', '--ff-only', cwd=self.clone)
        self.assertEqual((self.clone / 'icons/ui/menu.svg').read_text(), 'export')
        self.edit_remote('catalog.json', 'remote')
        self.run_sync('--inbox', str(self.downloads))
        self.assertEqual((self.repo / 'dist/result').read_text(), 'remote')
        self.assertEqual(self.git('rev-list', '--count', 'HEAD'), '3')

    def test_staged_work_blocks_sync(self):
        (self.repo / 'notes').write_text('mine')
        self.git('add', 'notes')
        (self.downloads / 'export.winner.json').write_text('bundle')
        self.run_sync('--inbox', str(self.downloads), ok=False)
        self.assertEqual(self.git('diff', '--cached', '--name-only'), 'notes')
        self.assertEqual((self.repo / 'catalog.json').read_text(), 'initial')

    def test_remote_tool_changes_require_review(self):
        original = (self.repo / 'tools/build.py').read_text()
        self.edit_remote('tools/build.py', 'raise Exception("unreviewed code")')
        self.run_sync(ok=False)
        self.assertEqual((self.repo / 'tools/build.py').read_text(), original)

    def test_unrelated_local_commit_is_never_pushed(self):
        self.git('commit', '--allow-empty', '-m', 'private draft')
        self.run_sync(ok=False)
        self.assertEqual(self.git('rev-list', '--count', 'main', cwd=self.remote), '1')

    def test_failed_push_retries_without_duplicate_commit(self):
        hook = self.remote / 'hooks/pre-receive'
        hook.write_text('#!/bin/sh\nexit 1\n')
        hook.chmod(0o755)
        (self.downloads / 'export.winner.json').write_text('bundle')
        self.run_sync('--inbox', str(self.downloads), ok=False)
        head = self.git('rev-parse', 'HEAD')
        hook.unlink()
        self.run_sync('--inbox', str(self.downloads))
        self.assertEqual(self.git('rev-parse', 'HEAD', cwd=self.remote), head)
        self.assertEqual(self.git('rev-list', '--count', 'HEAD'), '2')

    def test_divergence_preserves_both_histories(self):
        self.git('commit', '--allow-empty', '-m', 'private work')
        head = self.git('rev-parse', 'HEAD')
        self.edit_remote('catalog.json', 'from another designer')
        self.run_sync(ok=False)
        self.assertEqual(self.git('rev-parse', 'HEAD'), head)
        self.assertEqual(self.git('show', 'main:catalog.json', cwd=self.remote),
                         'from another designer')

    def test_watcher_processes_new_download_after_startup(self):
        import time
        with subprocess.Popen([sys.executable, 'tools/sync.py', '--watch', '--local',
                               '--inbox', str(self.downloads)], cwd=self.repo,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              env=self.env) as process:
            try:
                output = self.repo / 'dist/result'
                deadline = time.monotonic() + 15
                while not output.exists() and time.monotonic() < deadline:
                    time.sleep(0.1)
                self.assertTrue(output.exists())
                (self.downloads / 'new.winner.json').write_text('new export')
                while output.read_text() != 'new export' and time.monotonic() < deadline:
                    time.sleep(0.1)
                self.assertEqual(output.read_text(), 'new export')
            finally:
                process.terminate()
