import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

from zipfile import ZipFile

from tools.build import build
from tools.ingest import ingest
from tools.images import image_dimensions


def gif(frames=2, version=b'89a'):
    # Two-color, 1px GIF. Codes are clear (4), color index, end (5), LSB first.
    header = b'GIF'+version+b'\1\0\1\0\x80\0\0'+bytes.fromhex('009999ff9140')
    block = b',\0\0\0\0\1\0\1\0\0\2\2'
    return header+b''.join(block+bytes([0x44+8*(i%2), 1, 0]) for i in range(frames))+b';'


def box(kind, data):
    return struct.pack('>I4s',len(data)+8,kind)+data


def mp4_structure(handler=b'vide', size=(32,24), payload=b'sample'):
    # A synthetic sample table exercises the container independently of a codec.
    ftyp=box(b'ftyp',b'isom\0\0\0\0mp42')
    width,height=size
    tkhd=bytearray(84)
    struct.pack_into('>I',tkhd,12,1)
    struct.pack_into('>II',tkhd,76,width<<16,height<<16)
    entry=bytearray(78)
    struct.pack_into('>HH',entry,24,width,height)
    stsd=box(b'stsd',struct.pack('>II',0,1)+box(b'avc1',entry))
    stsz=box(b'stsz',struct.pack('>III',0,len(payload),1))
    stco=box(b'stco',struct.pack('>III',0,1,len(ftyp)+8))
    stsc=box(b'stsc',struct.pack('>IIIII',0,1,1,1,1))
    stts=box(b'stts',struct.pack('>IIII',0,1,1,1000))
    stbl=box(b'stbl',stsd+stsz+stco+stsc+stts)
    hdlr=box(b'hdlr',b'\0'*8+handler+b'\0'*12)
    track=box(b'trak',box(b'tkhd',tkhd)+box(b'mdia',hdlr+box(b'minf',stbl)))
    return ftyp+box(b'mdat',payload)+box(b'moov',track)


class MotionTests(unittest.TestCase):
    def test_animated_gif_versions(self):
        for version in (b'87a',b'89a'):
            self.assertEqual(image_dimensions(gif(version=version),'gif'),(1,1))

    def test_still_gif_is_also_a_valid_original(self):
        self.assertEqual(image_dimensions(gif(1),'gif'), (1,1))

    def test_invalid_gif(self):
        good=gif()
        for invalid in [gif(0),good[:-1],good+b'junk',good.replace(b'GIF89a',b'GIF90a'),
                        good[:6]+b'\0\0'+good[8:],good.replace(b'\x44\x01',b'\xff\xff'),
                        good.replace(b',\0\0\0\0',b',\1\0\0\0')]:
            with self.subTest(invalid=invalid[:10]),self.assertRaises(ValueError):
                image_dimensions(invalid,'gif')

    def test_mp4_video_track(self):
        self.assertEqual(image_dimensions(mp4_structure(),'mp4'),(32,24))

    def test_invalid_mp4(self):
        good=mp4_structure()
        for invalid in [good[:-1],good+b'junk',gif(),mp4_structure(handler=b'soun'),
                        mp4_structure(size=(0,24)),good.replace(b'mdat',b'free'),
                        good.replace(b'stsd',b'free'),good.replace(b'ftyp',b'junk'),
                        good.replace(b'stsz'+struct.pack('>III',0,6,1),
                                     b'stsz'+struct.pack('>III',0,600,1)),
                        good.replace(b'stco'+struct.pack('>III',0,1,28),
                                     b'stco'+struct.pack('>III',0,1,2))]:
            with self.subTest(invalid=invalid[:20]),self.assertRaises(ValueError):
                image_dimensions(invalid,'mp4')

    def test_motion_byte_limit(self):
        for fmt,src in [('gif',gif()),('mp4',mp4_structure())]:
            with self.assertRaises(ValueError):
                image_dimensions(src+b'\0'*(16_000_001-len(src)),fmt)

    @unittest.skipUnless(os.getenv('WINNER_TEST_FFMPEG') or shutil.which('ffmpeg'),
                         'optional real-encoder interoperability test requires ffmpeg')
    def test_ffmpeg_exports(self):
        ffmpeg=os.getenv('WINNER_TEST_FFMPEG') or shutil.which('ffmpeg')
        with tempfile.TemporaryDirectory() as tmp:
            for fmt,options in [('gif',[]),('mp4',['-c:v','libx264','-pix_fmt','yuv420p']),
                                ('mp4',['-c:v','libx264','-movflags','frag_keyframe+empty_moov'])]:
                target=Path(tmp)/('clip.'+fmt)
                subprocess.run([ffmpeg,'-loglevel','error','-y','-f','lavfi','-i',
                                'testsrc2=size=32x24:rate=4','-frames:v','4',*options,
                                str(target)],check=True)
                self.assertEqual(image_dimensions(target.read_bytes(),fmt),(32,24))
            audio=Path(tmp)/'audio.mp4'
            subprocess.run([ffmpeg,'-loglevel','error','-y','-f','lavfi','-i',
                            'sine=frequency=440:duration=0.2','-c:a','aac',str(audio)],check=True)
            with self.assertRaises(ValueError):
                image_dimensions(audio.read_bytes(),'mp4')

    def test_original_motion_assets_survive_prepare_ingest_and_build(self):
        source = Path(__file__).resolve().parents[1]
        prepare = source/'.agents/skills/winner-icon-sync/scripts/prepare.py'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'tools').mkdir()
            for tool in ('ingest.py', 'images.py'):
                shutil.copyfile(source/'tools'/tool, root/'tools'/tool)
            (root/'web').mkdir()
            (root/'NOTICE.txt').write_text('Test assets')
            catalog = root/'catalog.json'
            catalog.write_text(json.dumps(dict(categories=[dict(id='general')], icons=[])))
            raw = {'gif':gif(), 'mp4':mp4_structure()}
            nodes = []
            for index, (fmt, data) in enumerate(raw.items(), 1):
                filename = 'sample.'+fmt
                (root/filename).write_bytes(data)
                nodes.append(dict(id=f'1:{index}', file=filename, label=fmt, category='banners'))
            inventory = root/'inventory.json'
            inventory.write_text(json.dumps(dict(link='https://www.figma.com/design/ExampleFile/Demo?node-id=1-0',
                                                 projectId='common', nodes=nodes)))
            scan = dict(scanVersion=2, rootId='1:0', scanned=3, total=2, nextOffset=None, candidates=[
                dict(id='1:1',reason='fill',requiredFormat='gif',gifChecksums=[hashlib.sha1(raw['gif']).hexdigest()]),
                dict(id='1:2',reason='fill',requiredFormat='mp4')])
            (root/'image-scan.json').write_text(json.dumps(scan))
            cmd = [sys.executable, str(prepare), str(inventory), '--repo', str(root), '--out', str(root/'ready')]
            result = subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            package = Path(json.loads(result.stdout.splitlines()[-1])['file'])
            self.assertEqual(ingest(package, root), 2)
            rows = json.loads(catalog.read_text())['images']
            self.assertEqual({r['format']:(r['width'],r['height']) for r in rows},
                             {'gif':(1,1),'mp4':(32,24)})
            dist = root/'dist'
            build(root, dist)
            def unpack(path):
                return json.loads(path.read_text().split('=',1)[1].strip().removesuffix(';'))
            manifest = unpack(dist/'catalog.js')
            with ZipFile(dist/'winner-icons.zip') as archive:
                for row in manifest['images']:
                    fmt = row['format']
                    self.assertEqual((root/row['path']).read_bytes(), raw[fmt])
                    self.assertEqual(archive.read(row['path']), raw[fmt])
                    url = unpack(dist/manifest['packs'][row['pack']])[0][0]
                    prefix, payload = url.split(',',1)
                    self.assertEqual(prefix, {'gif':'data:image/gif;base64','mp4':'data:video/mp4;base64'}[fmt])
                    self.assertEqual(base64.b64decode(payload,validate=True), raw[fmt])
            self.assertEqual(len(manifest['images']), 2)
            (root/'sample.gif').write_bytes(gif(frames=3))
            failed = subprocess.run(cmd[:-1]+[str(root/'rejected')],capture_output=True,text=True)
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn('GIF 原件校验不一致', failed.stderr)
            self.assertFalse(list((root/'rejected').glob('*.winner.json')))
