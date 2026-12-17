import base64
import json
from pathlib import Path
import struct
import tempfile
import unittest
from zipfile import ZipFile
import zlib

from tools.build import build
from tools.ingest import ingest
from tools.sync import ASSET


def png(color=b'\x00\x88\x99'):
    def chunk(tag, value):
        return (struct.pack('>I',len(value))+tag+value+
                struct.pack('>I',zlib.crc32(tag+value)))
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',1,1,8,2,0,0,0))+
            chunk(b'IDAT',zlib.compress(b'\0'+color))+chunk(b'IEND',b''))


SVG = ('<?xml version="1.0" encoding="UTF-8"?>\r\n<!-- Artist note -->\r\n'
       '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-2 0 24 19.5">'
       '<rect x="0" y="0" width="1" height="2"/></svg>\r\n')


class ImageSvgTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.catalog = self.root/'catalog.json'
        self.catalog.write_text('{"categories":[],"icons":[]}')
        self.package = self.root/'item.winner.json'
        self.vector = self.root/'images/logos/art.svg'
        (self.root/'web').mkdir()
        (self.root/'NOTICE.txt').write_text('Test artwork')
        self.row = dict(name='art', category='logos', format='png', data=base64.b64encode(png()).decode())

    def run_import(self, *items):
        self.package.write_text(json.dumps(dict(version=1,images=items or [self.row])))
        return ingest(self.package,self.root)

    def test_pair_round_trip_preserves_original_utf8_and_packs_both_files(self):
        self.assertEqual(self.run_import(dict(self.row,svg=SVG)),1)
        self.assertEqual(self.run_import(dict(self.row,svg=SVG)),0)
        row, = json.loads(self.catalog.read_text())['images']
        expected = dict(svgPath='images/logos/art.svg',svgBytes=len(SVG.encode()),svgWidth=24,svgHeight=19.5)
        self.assertEqual({k:row[k] for k in expected},expected)
        self.assertTrue(ASSET.fullmatch(row['svgPath']))
        self.assertEqual(self.vector.read_bytes(),SVG.encode())
        dist = self.root/'dist'
        build(self.root,dist)
        def load(path):
            return json.loads(path.read_text().split('=',1)[1].strip().removesuffix(';'))
        manifest = load(dist/'catalog.js')
        item, = manifest['images']
        self.assertEqual({k:item[k] for k in expected},expected)
        (primary, vector, variants), = load(dist/manifest['packs'][item['pack']])
        self.assertEqual(set(variants), {"2","4"})
        self.assertEqual(primary,'data:image/png;base64,'+base64.b64encode(png()).decode())
        self.assertEqual(vector,'data:image/svg+xml;base64,'+base64.b64encode(SVG.encode()).decode())
        with ZipFile(dist/'winner-icons.zip') as archive:
            self.assertEqual(archive.read(row['path']),png())
            self.assertEqual(archive.read(row['svgPath']),SVG.encode())

    def test_paired_update_requires_vector_if_primary_changed(self):
        self.run_import(dict(self.row,svg=SVG))
        self.assertEqual(self.run_import(),0)
        before=self.catalog.read_bytes()
        replacement=dict(self.row,data=base64.b64encode(png(b'\xff\xff\xff')).decode())
        with self.assertRaisesRegex(ValueError,'SVG'):
            self.run_import(replacement)
        self.assertEqual(self.catalog.read_bytes(),before)
        self.assertEqual(self.vector.read_bytes(),SVG.encode())
        self.assertEqual(self.vector.with_suffix('.png').read_bytes(),png())
        self.assertEqual(self.run_import(dict(replacement,svg=SVG.replace('19.5','20'))),1)
        self.assertEqual(json.loads(self.catalog.read_text())['images'][0]['svgHeight'],20)

    def test_same_size_svg_only_change_rebuilds_while_png_only_keeps_the_pair(self):
        self.run_import(dict(self.row,svg=SVG))
        edited=SVG.replace('width="1"','width="2"')
        self.assertEqual(len(edited),len(SVG))
        self.assertEqual(self.run_import(dict(self.row,svg=edited)),1)
        self.assertEqual(self.run_import(),0)
        self.assertEqual(self.vector.read_bytes(),edited.encode())

    def test_invalid_vectors_and_duplicate_names_cannot_partially_write(self):
        bad=SVG.replace('<rect','<script')
        for rows in [[dict(self.row,svg=x)] for x in (None,False,'',bad,SVG.replace('UTF-8','UTF-7'))]+[
                [self.row,dict(self.row,svg=SVG)]]:
            with self.subTest(rows=len(rows)), self.assertRaises(ValueError):
                self.run_import(*rows)
            self.assertFalse((self.root/'images').exists())

    def test_refuses_unregistered_vectors_and_symlinks(self):
        self.vector.parent.mkdir(parents=True)
        self.vector.write_text('owned')
        with self.assertRaises(ValueError):
            self.run_import(dict(self.row,svg=SVG))
        self.assertEqual(self.vector.read_text(),'owned')
        self.vector.unlink()
        self.vector.symlink_to(self.root/'elsewhere')
        with self.assertRaises(ValueError):
            self.run_import(dict(self.row,svg=SVG))
        self.assertFalse((self.root/'elsewhere').exists())

    def test_build_verifies_paired_file_and_metadata(self):
        self.run_import(dict(self.row,svg=SVG))
        source=self.catalog.read_bytes()
        for field,value in [('svgPath','../external.svg'),('svgWidth',1),('svgBytes',100)]:
            data=json.loads(source)
            data['images'][0][field]=value
            self.catalog.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                build(self.root,self.root/'dist')
        self.catalog.write_bytes(source)
        elsewhere=self.root/'external.svg'
        self.vector.rename(elsewhere)
        self.vector.symlink_to(elsewhere)
        with self.assertRaises(ValueError):
            build(self.root,self.root/'dist')
        self.vector.unlink()
        self.vector.write_bytes(SVG.replace('<rect','<evil').encode())
        with self.assertRaises(ValueError):
            build(self.root,self.root/'dist')
