import importlib.util, json, tempfile, unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("pack_figma", ROOT/"skills/winner-icon-sync/scripts/prepare.py")
helper=importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)

class SkillTest(unittest.TestCase):
    def setUp(self):
        new=tempfile.TemporaryDirectory()
        self.addCleanup(new.cleanup)
        self.d=Path(new.name)
        self.data={'link':'https://www.figma.com/design/PrivateFileKey123/Test?node-id=15-24','project':'采购助手','nodes':[]}
        for index in (1,2):
            name=f'icon{index}.svg'
            (self.d/name).write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><circle r="4"/></svg>')
            self.data['nodes'].append(dict(id=f'22:{index}',label='对话',file=name,category='communication'))
        self.catalog=dict(categories=[{'id':'communication'},{'id':'general'}],icons=[])

    def test_id_is_stable_over_label_order_and_project_rename(self):
        original=helper.prepare(self.data,self.d,self.catalog)
        self.assertNotIn('PrivateFileKey123',json.dumps(original))
        self.assertNotEqual(original['icons'][0]['name'],original['icons'][1]['name'])
        self.data['nodes'].reverse()
        self.data['project']='采购项目'
        self.data['nodes'][1]['label']='新的名字'
        again=helper.prepare(self.data,self.d,self.catalog)
        self.assertEqual(original['project']['id'],again['project']['id'])
        self.assertEqual(original['icons'][0]['name'],again['icons'][1]['name'])

    def test_reuses_existing_menu_and_category(self):
        self.catalog['projects']=[{'id':'purchase','label':'采购助手'}]
        first=helper.prepare(self.data,self.d,self.catalog)
        self.assertEqual(first['project']['id'],'purchase')
        self.catalog['icons']=[dict(name='purchase--'+first['icons'][0]['name'],category='communication')]
        self.data['nodes'][0].pop('category')
        second=helper.prepare(self.data,self.d,self.catalog)
        self.assertEqual(second['icons'][0]['category'],'communication')

    def test_reject_path_escape_duplicate_or_non_figma_link(self):
        for case in ('path','duplicate','address','missing'):
            d=json.loads(json.dumps(self.data))
            if case=='path':d['nodes'][0]['file']='../outside.svg'
            if case=='duplicate':d['nodes'][1]['id']=d['nodes'][0]['id']
            if case=='address':d['link']='https://www.figma.com.fake/design/key'
            if case=='missing':d['nodes']=[]
            with self.assertRaises(ValueError,msg=case):helper.prepare(d,self.d,self.catalog)
