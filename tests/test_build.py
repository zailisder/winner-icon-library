from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile
from tools.build import build
import json

ROOT = Path(__file__).resolve().parents[1]

class BuildTests(TestCase):
    def test_complete_catalog_matches_packs_and_archive(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / 'dist'
            build(ROOT, out)
            catalog = json.loads((out / 'catalog.js').read_text().split('=',1)[1].strip().rstrip(';'))
            self.assertEqual(len(catalog['categories']),39)
            self.assertGreaterEqual(len(catalog['icons']),9931)
            expected = json.loads((ROOT/'catalog.json').read_text())['icons']
            self.assertEqual([i['name'] for i in catalog['icons']], [i['name'] for i in expected])
            with ZipFile(out/'winner-icons.zip') as archive:
                self.assertIn('NOTICE.txt',archive.namelist())
                names = [f for f in archive.namelist() if f.startswith('icons/') and f.endswith('.svg')]
                self.assertEqual(len(names),len(expected))
                for p, filename in enumerate(catalog['packs']):
                    pack = json.loads((out/filename).read_text().split('=',1)[1].strip().rstrip(';'))
                    for j, (svg, original) in enumerate(pack):
                        i = expected[p*catalog['perPack'] + j]
                        path = f"{i['category']}/{i['name']}.svg"
                        self.assertEqual(svg,archive.read('icons/'+path).decode().strip())
                        self.assertEqual(bool(original),bool(i.get('hasOriginal')))
                        if original:
                            self.assertEqual(original,archive.read('originals/'+path).decode().strip())
                self.assertNotIn('sourceNodeId',str(catalog))
