import base64
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile
import zlib

from tools.build import build
from tools.ingest import ingest
from tools.sync import ASSET


def png(width, height, fill=0):
    def chunk(kind, data):
        return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data))
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,8,0,0,0,0))+
            chunk(b'IDAT',zlib.compress((b'\0'+bytes([fill])*width)*height))+chunk(b'IEND',b''))


def image(scale=2):
    samples={1:png(3,2),2:png(5,4),4:png(10,8)}
    if scale==1:
        samples={1:png(3,2),2:png(6,4),4:png(12,8)}
    return dict(name='photo',category='photos',format='png',scale=scale,
                data=base64.b64encode(samples[scale]).decode(),
                scales={str(k):dict(data=base64.b64encode(v).decode(),source='figma')
                        for k,v in samples.items() if k!=scale})


class DensityTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.catalog=self.root/'catalog.json'
        self.catalog.write_text('{"categories":[],"icons":[]}')
        (self.root/'web').mkdir()
        (self.root/'NOTICE.txt').write_text('Generated fixtures')

    def put(self,item):
        package=self.root/'density.winner.json'
        package.write_text(json.dumps(dict(version=1,images=[item])))
        return ingest(package,self.root)

    def test_density_round_trip_and_replacement(self):
        item=image()
        self.assertEqual(self.put(item),1)
        self.assertEqual(self.put(item),0)
        row,=json.loads(self.catalog.read_text())['images']
        self.assertEqual(row['scale'],2)
        self.assertEqual(row['scales']['2']['path'],row['path'])
        self.assertEqual(row['scales']['2']['source'],'original')
        for k in ('1','4'):
            record=row['scales'][k]
            self.assertEqual(record['source'],'figma')
            self.assertEqual(record['path'],'images/photos/photo@'+k+'x.png')
            self.assertEqual((self.root/record['path']).read_bytes(),base64.b64decode(item['scales'][k]['data']))
            self.assertTrue(ASSET.fullmatch(record['path']))
        dist=self.root/'dist'
        build(self.root,dist)
        def load(p):return json.loads(p.read_text().split('=',1)[1].strip().removesuffix(';'))
        manifest=load(dist/'catalog.js')
        card,=manifest['images']
        self.assertEqual(card['scales'],row['scales'])
        (primary,vector,variants),=load(dist/manifest['packs'][card['pack']])
        self.assertIsNone(vector)
        self.assertEqual(primary,'data:image/png;base64,'+item['data'])
        self.assertEqual(variants,{k:'data:image/png;base64,'+v['data'] for k,v in item['scales'].items()})
        with ZipFile(dist/'winner-icons.zip') as archive:
            for record in row['scales'].values():
                self.assertEqual(archive.read(record['path']),(self.root/record['path']).read_bytes())
        self.assertEqual(self.put(image(1)),1)
        self.assertFalse((self.root/row['scales']['1']['path']).exists())
        self.assertTrue((self.root/'images/photos/photo@2x.png').exists())

    def test_invalid_and_unregistered_variants_leave_no_partial_import(self):
        for key,value in [('scale',True),('scales',{'1':{}}),('scale',3)]:
            with self.assertRaises(ValueError):
                self.put(dict(image(),**{key:value}))
        for key,value in [('source','original'),('data',base64.b64encode(png(2,2)).decode()),('data','hello')]:
            item=image()
            item['scales']['4'][key]=value
            with self.assertRaises(ValueError):
                self.put(item)
        self.assertFalse((self.root/'images').exists())
        target=self.root/'images/photos/photo@1x.png'
        target.parent.mkdir(parents=True)
        target.write_bytes(b'private')
        with self.assertRaises(ValueError): self.put(image())
        self.assertEqual(target.read_bytes(),b'private')
        target.unlink()
        target.symlink_to(self.root/'outside')
        with self.assertRaises(ValueError): self.put(image())
        self.assertFalse((self.root/'outside').exists())

    def test_scale_hint_invokes_generator_after_validating_vector(self):
        scripts=self.root/'tools'
        scripts.mkdir()
        source=Path(__file__).resolve().parents[1]/'tools'
        for script in ('ingest.py','images.py'):
            shutil.copyfile(source/script,scripts/script)
        full=image()
        variants=full.pop('scales')
        generator=("from pathlib import Path\ndef ensure_scales(item):\n"
                   "    assert item['scale'] == 2\n"
                   "    Path(__file__).with_name('called').touch()\n"
                   "    item['scales']="+repr(variants)+"\n")
        (scripts/'densities.py').write_text(generator)
        package=self.root/'hint.winner.json'
        def run(item):
            package.write_text(json.dumps(dict(version=1,images=[item])))
            return subprocess.run([sys.executable,str(scripts/'ingest.py'),str(package)],
                                  capture_output=True,text=True)
        self.assertNotEqual(run(dict(full,svg='<svg/>')).returncode,0)
        self.assertFalse((scripts/'called').exists())
        result=run(full)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertTrue((scripts/'called').is_file())
        self.assertEqual(json.loads(self.catalog.read_text())['images'][0]['scale'],2)

    def test_motion_replaces_static_without_old_files_or_catalog_fields(self):
        # Two frames using the same 1px global palette.
        header=bytes.fromhex('47494638396101000100800000009999ff9140')
        frame=bytes.fromhex('2c0000000001000100000202440100')
        motion=header+frame+frame+b';'
        self.put(image())
        row=image()
        row.update(format='gif',data=base64.b64encode(motion).decode())
        with self.assertRaises(ValueError):
            self.put(row)
        del row['scale'],row['scales']
        self.assertEqual(self.put(row),1)
        directory=self.root/'images/photos'
        self.assertEqual([p.name for p in directory.iterdir()],['photo.gif'])
        record,=json.loads(self.catalog.read_text())['images']
        self.assertNotIn('scale',record)
        self.assertNotIn('scales',record)
        self.assertFalse(ASSET.fullmatch('images/photos/photo@2x.gif'))
        self.assertFalse(ASSET.fullmatch('images/photos/photo@3x.png'))

    def test_legacy_repeat_keeps_existing_original_scale_and_designer_variants(self):
        full=image()
        self.put(full)
        snapshot=self.catalog.read_bytes()
        del full['scale'],full['scales']
        self.assertEqual(self.put(full),0)
        self.assertEqual(self.catalog.read_bytes(),snapshot)

    def test_old_catalog_builds_the_original_two_element_pack(self):
        self.put(image())
        data=json.loads(self.catalog.read_text())
        row,=data['images']
        del row['scale'],row['scales']
        self.catalog.write_text(json.dumps(data))
        dist=self.root/'dist'
        build(self.root,dist)
        pack,=list((dist/'data').glob('*.js'))
        pair,=json.loads(pack.read_text().split('=',1)[1].strip().removesuffix(';'))
        self.assertEqual(len(pair),2)
        with ZipFile(dist/'winner-icons.zip') as archive:
            self.assertNotIn('images/photos/photo@4x.png',archive.namelist())

    def test_build_revalidates_catalog_and_variant_bytes(self):
        self.put(image())
        data=json.loads(self.catalog.read_text())
        record=data['images'][0]['scales']['4']
        record['path']='../outside'
        self.catalog.write_text(json.dumps(data))
        with self.assertRaises(ValueError): build(self.root,self.root/'dist')
        record['path']='images/photos/photo@4x.png'
        self.catalog.write_text(json.dumps(data))
        (self.root/record['path']).write_bytes(png(2,2))
        with self.assertRaises(ValueError): build(self.root,self.root/'dist')
