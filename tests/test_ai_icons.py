import json
from pathlib import Path
import subprocess
import sys
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


class IconUseTests(unittest.TestCase):
    def query(self, *terms, success=True):
        result = subprocess.run([sys.executable, 'ai/lookup.py', *terms],
                                cwd=ROOT, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0 if success else 1, result.stderr + result.stdout[:500])
        return json.loads(result.stdout)

    def test_regular_nav_and_stats_one_batch(self):
        terms = ['首页', '心声小铺', '消息中心', '我', '管理员后台', '添火', '对话', '点赞', '客服']
        labels = ['house-2', 'bag-shopping-2', 'bell', 'user', 'shield-check',
                  'flame', 'message', 'heart', 'headset']
        result = self.query('--svg', *terms)
        self.assertEqual([i['query'] for i in result['matches']], terms)
        for item, label in zip(result['matches'], labels):
            self.assertIn('necle-18px-' + label + '-1-', item['path'])
            self.assertEqual(item['svg'], (ROOT / item['path']).read_text().strip())
            root = ET.fromstring(item['svg'])
            self.assertEqual(root.get('viewBox'), '0 0 18 18')
            self.assertEqual({p.get('stroke-width') for p in root.iter()
                              if p.get('stroke') == 'currentColor'}, {'1.5'})
        self.query('--check', *(item['path'] for item in result['matches']))
        report = self.query('bell', '不存在的用途', success=False)
        self.assertEqual(report['missing'], ['不存在的用途'])
        self.assertEqual(report['matches'][0]['path'], result['matches'][2]['path'])

    def test_guard_detects_wrong_size_style_and_unreviewed_assets(self):
        bell = 'icons/time/necle-18px-bell-1-6671-79767.svg'
        for other in ['icons/time/necle-12px-bell-1-6671-79538.svg',
                      'icons/time/necle-18px-bell-2-6671-118833.svg',
                      'icons/users/user.svg', '../outside.svg']:
            with self.subTest(other=other):
                report = self.query('--check', bell, other, success=False)
                self.assertIn(other, json.dumps(report['issues']))
        self.query('--size', '16', '--check', bell, success=False)
        self.query('--size', '12', '--check', 'icons/time/necle-12px-bell-1-6671-79538.svg')

    def test_all_assets_discoverable_and_preferred_files_are_real(self):
        index = read('ai/index.json')
        self.assertLess((ROOT/'ai/index.json').stat().st_size, 64000)
        catalog = read('catalog.json')
        expected = {'icons/{category}/{name}.svg'.format(**icon) for icon in catalog['icons']}
        seen = {}
        for group in index['categories'] + index['projects']:
            rows = read(group['file'])
            self.assertEqual(len(rows), group['count'])
            for row in rows:
                self.assertNotIn(row[0], seen)
                seen[row[0]] = row
        self.assertEqual(set(seen), expected)
        self.assertEqual(seen['icons/communication/chat.svg'][2:], ['tdesign', 24, 'outline', 2])
        pack = read('ai/regular.json')
        self.assertGreaterEqual(len(index['intents']), 75)
        for entry in index['intents'].values():
            self.assertEqual(pack[entry['paths'][0]], (ROOT/entry['paths'][0]).read_text().strip())
            for path in entry['paths']:
                self.assertEqual(seen[path][2:], ['necle', 18, 'outline', 1.5])
        project = index['projects'][0]
        row = read(project['file'])[0]
        self.query('--check', row[0], success=False)
        self.assertEqual(self.query('--project', project['label'], row[1])['matches'][0]['path'], row[0])
        self.assertEqual(self.query('--project', project['id'], 'search')['matches'][0]['path'],
                         self.query('--project', project['id'], '搜索')['matches'][0]['path'])

    def test_project_group_checked_at_use_time(self):
        result = self.query('--project', 'Winner Harness', '搜索', '下载', '原型设计', success=False)
        search, download, design = [item['path'] for item in result['matches']]
        self.assertEqual(result['issues'][0][0], design)
        self.query('--project', 'Winner Harness', '--check', search, download)
        self.query('--project', 'Winner Harness', '--check', search, design, success=False)
        group = self.query('--project', 'Winner Harness', '--svg', '搜索', '下载')
        self.assertTrue(all('svg' in item for item in group['matches']))
        rejected = self.query('--project', 'Winner Harness', '--svg', '搜索', '原型设计', success=False)
        self.assertTrue(rejected['issues'])
        self.assertFalse(any('svg' in item for item in rejected['matches']))
