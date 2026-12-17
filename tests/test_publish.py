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

    def test_platform_script_is_allowed_only_after_our_complete_page(self):
        from tools.publish import same_page
        page = b'<html><body>Winner</body></html>'
        extra = b'<script>(function(){var src="/cdn-cgi/challenge-platform/scripts/jsd/main.js"})()</script>'
        self.assertTrue(same_page(page, page))
        self.assertTrue(same_page(page.replace(b'</body>',extra+b'</body>'),page))
        self.assertFalse(same_page(page.replace(b'Winner',b'wrong'),page))
        self.assertFalse(same_page(page.replace(b'</body>',b'<script>bad()</script></body>'),page))
