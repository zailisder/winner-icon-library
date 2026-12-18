from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile
from tools.build import build
import base64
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
            source = json.loads((ROOT/'catalog.json').read_text())
            expected = source['icons']
            for icon, entry in zip(expected, catalog['icons']):
                self.assertEqual(entry.get('originalSize'), icon.get('originalSize'))
                self.assertEqual(entry.get('viewBox'), icon.get('viewBox'))
            regular = [icon for icon in catalog['icons'] if icon.get('isRegular')]
            self.assertGreaterEqual(len(regular), 3419)
            self.assertTrue(all(icon['collection']=='necle' and icon['variant']=='outline'
                                and icon['originalSize']==[18,18] and not icon.get('project') for icon in regular))
            self.assertEqual([i['name'] for i in catalog['icons']], [i['name'] for i in expected])
            with ZipFile(out/'winner-icons.zip') as archive:
                self.assertIn('NOTICE.txt',archive.namelist())
                self.assertEqual(archive.read('winner-icons.js'),(ROOT/'winner-icons.js').read_bytes())
                names = [f for f in archive.namelist() if f.startswith('icons/') and f.endswith('.svg')]
                self.assertEqual(len(names),len(expected))
                icon_packs = (len(expected) + catalog['perPack'] - 1) // catalog['perPack']
                for p, filename in enumerate(catalog['packs'][:icon_packs]):
                    pack = json.loads((out/filename).read_text().split('=',1)[1].strip().rstrip(';'))
                    for j, (svg, original) in enumerate(pack):
                        i = expected[p*catalog['perPack'] + j]
                        path = f"{i['category']}/{i['name']}.svg"
                        self.assertEqual(svg,archive.read('icons/'+path).decode().strip())
                        self.assertEqual(bool(original),bool(i.get('hasOriginal')))
                        if original:
                            self.assertEqual(original,archive.read('originals/'+path).decode().strip())
                images = source.get('images', [])
                self.assertEqual(catalog['imageCategories'],source.get('imageCategories',[]))
                self.assertEqual(len(catalog['images']),len(images))
                self.assertEqual(len(catalog['packs']),icon_packs+len(images))
                for number, (image, entry) in enumerate(zip(images,catalog['images']), icon_packs):
                    self.assertEqual(entry['pack'],number)
                    raw = archive.read(image['path'])
                    self.assertEqual(raw,(ROOT/image['path']).read_bytes())
                    text = (out/catalog['packs'][number]).read_text()
                    url = json.loads(text.split('=',1)[1].strip().rstrip(';'))[0][0]
                    self.assertEqual(base64.b64decode(url.split(',',1)[1]),raw)
                self.assertNotIn('sourceNodeId',str(catalog))

    def test_project_identity_reaches_gallery(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'web').mkdir()
            (root/'NOTICE.txt').write_text('notice')
            path=root/'icons/general/proj--home.svg'
            path.parent.mkdir(parents=True)
            path.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><circle r="5"/></svg>')
            (root/'catalog.json').write_text(json.dumps(dict(projects=[dict(id='proj',label='采购助手')],categories=[dict(id='general')],icons=[dict(project='proj',name='proj--home',category='general')])))
            build(root,root/'dist')
            data=json.loads((root/'dist/catalog.js').read_text().split('=',1)[1].strip().rstrip(';'))
            self.assertEqual(data['projects'],[{'id':'proj','label':'采购助手'}])
            self.assertEqual(data['icons'][0]['project'],'proj')

    def test_image_pack_archive_and_validation(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'web').mkdir()
            (root/'NOTICE.txt').write_text('notice')
            pixel = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGNgYGAAAAAEAAH2FzhVAAAAAElFTkSuQmCC')
            path = root/'images/banners/spring.png'
            path.parent.mkdir(parents=True)
            path.write_bytes(pixel)
            item = dict(name='spring', label='春日', category='banners', tags=['春'],
                        format='png', width=1, height=1, bytes=len(pixel), path='images/banners/spring.png')
            data = dict(categories=[], icons=[], imageCategories=[dict(id='banners',label='横幅',english='Banners')], images=[item])
            def run():
                (root/'catalog.json').write_text(json.dumps(data))
                build(root,root/'dist')
            run()
            manifest=json.loads((root/'dist/catalog.js').read_text().split('=',1)[1].strip().rstrip(';'))
            self.assertEqual(manifest['images'], [dict(item,pack=0)])
            raw=(root/'dist'/manifest['packs'][0]).read_text()
            pack=json.loads(raw.split('=',1)[1].strip().rstrip(';'))
            self.assertEqual(pack, [['data:image/png;base64,'+base64.b64encode(pixel).decode(),None]])
            with ZipFile(root/'dist/winner-icons.zip') as archive:
                self.assertEqual(archive.read(item['path']),pixel)
            for field, invalid in [('path','../other.png'),('bytes',1),('category','unregistered'),('project','unknown')]:
                with self.subTest(field=field):
                    data['images']=[dict(item,**{field:invalid})]
                    with self.assertRaises(ValueError):
                        run()
            data['images']=[item,item]
            with self.assertRaises(ValueError):
                run()
            data['images']=[item]
            target=root/'outside'
            path.rename(target)
            path.symlink_to(target)
            with self.assertRaises(ValueError):
                run()
