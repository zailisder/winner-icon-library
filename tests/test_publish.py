import gzip, json, tempfile, unittest
from pathlib import Path
from tools.publish import package

class PublishTests(unittest.TestCase):
    def test_ranges_match_public_files_and_skip_unlisted_inputs(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            for name in ('index.html','app.js','style.css','catalog.js','winner-icons.zip','.env','logo.svg','NOTICE.txt'):
                (base/name).write_bytes(name.encode()*100)
            (base/'data').mkdir()
            (base/'data/0000000000000000.js').write_text('test pack')
            blob=package(base)
            head,data=blob.split(b'\n',1)
            files=json.loads(head)
            self.assertNotIn('.env',files)
            self.assertIn('data/0000000000000000.js',files)
            for name,(offset,size,compressed) in files.items():
                value=data[offset:offset+size]
                self.assertEqual(gzip.decompress(value) if compressed else value,(base/name).read_bytes())
