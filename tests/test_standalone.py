import base64
import gzip
from html.parser import HTMLParser
import json
from pathlib import Path
import tempfile
import unittest

from tools.standalone import make_standalone


class EmbeddedData(HTMLParser):
    def __init__(self):
        super().__init__()
        self.current = None
        self.blocks = {}
        self.refs = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'script':
            self.current = attrs.get('id')
        for key in ('href', 'src'):
            if key in attrs:
                self.refs.append(attrs[key])

    def handle_endtag(self, tag):
        if tag == 'script':
            self.current = None

    def handle_data(self, data):
        if self.current:
            self.blocks[self.current] = data


class StandaloneTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.dist = self.root / 'dist'
        self.dist.mkdir()
        self.out = self.root / 'gallery.html'
        self.label = '</script><script>bad()</script> & 名称'
        self.icon = '<svg xmlns="http://www.w3.org/2000/svg"><title>样例</title></svg>'
        web = Path(__file__).resolve().parents[1] / 'web'
        for asset in ('index.html', 'app.js', 'logo.svg', 'style.css'):
            (self.dist / asset).write_bytes((web / asset).read_bytes())
        self.catalog = dict(packs=['data/'+'0'*16+'.js'], icons=[dict(label=self.label)],
                            perPack=96, hasPlugin=True)
        (self.dist / 'catalog.js').write_text('window.iconCatalog='+json.dumps(self.catalog)+';\n')
        chunk = self.dist / self.catalog['packs'][0]
        chunk.parent.mkdir()
        chunk.write_text('window.iconPacks[0]='+json.dumps([[self.icon, None]])+';\n')
        for name in ('NOTICE.txt', 'winner-icons.zip', 'winner-figma.zip', 'sync.md'):
            (self.dist / name).write_bytes(name.encode())

    def test_portable_content_and_determinism(self):
        make_standalone(self.dist, self.out)
        output = self.out.read_text()
        parser = EmbeddedData()
        parser.feed(output)
        self.assertNotIn(self.label, output)
        self.assertFalse({'catalog.js', 'app.js', 'style.css', 'logo.svg', './index.html',
                          'winner-icons.zip', 'winner-figma.zip', 'NOTICE.txt'} & set(parser.refs))
        for key, value in [('winner-catalog', self.catalog), ('winner-pack-0', [[self.icon, None]])]:
            self.assertEqual(json.loads(gzip.decompress(base64.b64decode(parser.blocks[key]))), value)
        self.assertEqual(base64.b64decode(parser.blocks['winner-archive']), b'winner-icons.zip')
        self.assertEqual(base64.b64decode(parser.blocks['winner-plugin']), b'winner-figma.zip')
        self.assertEqual(base64.b64decode(parser.blocks['winner-notice']), b'NOTICE.txt')
        self.assertEqual(base64.b64decode(parser.blocks['winner-sync-doc']), b'sync.md')
        make_standalone(self.dist, self.out)
        self.assertEqual(output, self.out.read_text())

    def test_sdk_comment_and_script_literals_cannot_swallow_the_end_tag(self):
        with (self.dist / 'app.js').open('a') as app:
            app.write('const example = "<!-- <script>";')
        make_standalone(self.dist, self.out)
        self.assertIn(r'"\x3c!-- <script>"', self.out.read_text())

    def test_image_uses_manifest_pack_number(self):
        relative='data/'+'1'*16+'.js'
        self.catalog.update(images=[dict(name='hero',pack=1)])
        self.catalog['packs'].append(relative)
        (self.dist/'catalog.js').write_text('window.iconCatalog='+json.dumps(self.catalog)+';')
        pair=[['data:image/webp;base64,AA==',None]]
        (self.dist/relative).write_text('window.iconPacks[1]='+json.dumps(pair)+';')
        make_standalone(self.dist,self.out)
        parser=EmbeddedData()
        parser.feed(self.out.read_text())
        self.assertEqual(json.loads(gzip.decompress(base64.b64decode(parser.blocks['winner-pack-1']))),pair)

    def test_missing_image_pack_is_rejected(self):
        self.catalog['images'] = [dict(name='hero',pack=1)]
        (self.dist/'catalog.js').write_text('window.iconCatalog='+json.dumps(self.catalog)+';')
        with self.assertRaisesRegex(ValueError,'pack count'):
            make_standalone(self.dist,self.out)
        self.assertFalse(self.out.exists())

    def test_invalid_data_leaves_existing_output_intact(self):
        self.out.write_text('previous')
        (self.dist / self.catalog['packs'][0]).write_text('bad();')
        with self.assertRaises(ValueError):
            make_standalone(self.dist, self.out)
        self.assertEqual(self.out.read_text(), 'previous')

    def test_refuses_catalog_path_outside_dist(self):
        self.catalog['packs'] = ['../outside.js']
        (self.dist / 'catalog.js').write_text('window.iconCatalog='+json.dumps(self.catalog)+';')
        with self.assertRaises(ValueError):
            make_standalone(self.dist, self.out)
        self.assertFalse(self.out.exists())
