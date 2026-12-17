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

    def test_large_release_links_to_exact_git_archive_without_losing_packs(self):
        from tools.publish import release
        from io import BytesIO
        from zipfile import ZipFile
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            revision = "a"*40
            html = b'<a href="winner-icons.zip" download>Assets</a><a href="winner-web.zip" download>SDK</a>'
            (base / 'index.html').write_bytes(html)
            for name in ('app.js','style.css','catalog.js','NOTICE.txt','logo.svg'):
                (base/name).write_text(name)
            (base / 'data').mkdir()
            pack = 'data/0000000000000000.js'
            (base / pack).write_bytes(b'packed artwork')
            for file in ('winner-icons.zip','winner-web.zip'):
                (base/file).write_bytes(b'large download'*1000)
            body, page = release(base, limit=4000, revision=revision)
            self.assertLessEqual(len(body),4000)
            manifest, payload = body.split(b'\n',1)
            files = json.loads(manifest)
            self.assertNotIn('winner-web.zip',files)
            start,length,_ = files[pack]
            self.assertEqual(gzip.decompress(payload[start:start+length]), b'packed artwork')
            start,length,_ = files['winner-icons.zip']
            with ZipFile(BytesIO(payload[start:start+length])) as archive:
                self.assertIn(revision,archive.read('DOWNLOAD.txt').decode())
            self.assertEqual(page.count(('archive/'+revision+'.zip').encode()),2)
            self.assertEqual((base/'index.html').read_bytes(),html)
            with self.assertRaisesRegex(ValueError,'容量'):
                release(base,limit=12,revision=revision)
