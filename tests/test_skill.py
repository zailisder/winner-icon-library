import importlib.util, json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("pack_figma", ROOT/".agents/skills/winner-icon-sync/scripts/prepare.py")
helper=importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)

class SkillTest(unittest.TestCase):
    def setUp(self):
        new=tempfile.TemporaryDirectory()
        self.addCleanup(new.cleanup)
        self.d=Path(new.name)
        self.data={'link':'https://www.figma.com/design/ExampleFileKey123/Test?node-id=15-24','project':'采购助手','nodes':[]}
        for index in (1,2):
            name=f'icon{index}.svg'
            (self.d/name).write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><circle r="4"/></svg>')
            self.data['nodes'].append(dict(id=f'22:{index}',label='对话',file=name,category='communication'))
        self.catalog=dict(categories=[{'id':'communication'},{'id':'general'}],icons=[])

    def test_id_is_stable_over_label_order_and_project_rename(self):
        original=helper.prepare(self.data,self.d,self.catalog)
        self.assertNotIn('ExampleFileKey123',json.dumps(original))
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

    def classify(self, **fields):
        node = self.data["nodes"][0].copy()
        del node["category"]
        node.update(fields)
        data = dict(self.data, nodes=[node])
        return helper.prepare(data, self.d, self.catalog)["icons"][0]["category"]

    def test_classification_by_group_common_name_semantics_and_tags(self):
        self.catalog["categories"] = json.loads((ROOT / "catalog.json").read_text())["categories"]
        self.catalog["icons"] = [dict(name="review-lane", label="审批通道", category="navigation")]
        self.assertEqual(self.classify(label="雷雨", category="general", group="天气"), "general")
        self.assertEqual(self.classify(label="雷雨", group=["系统", "地图与位置"]), "maps")
        self.assertEqual(self.classify(label="雷雨", group="通用组件 / Sound & music"), "sound-music")
        self.assertEqual(self.classify(label="审批通道"), "navigation")
        self.assertEqual(self.classify(label="图标 1", name="shoppingCart"), "shopping")
        self.assertEqual(self.classify(label="消息对话"), "communication")
        self.assertEqual(self.classify(label="图标 1", tags=["battery"]), "technology-devices")
        self.assertEqual(self.classify(label="搜索"), "general")

    def test_respect_prior_category_and_reuse_same_project_across_files(self):
        self.catalog["projects"] = [{"id":"example","label":self.data["project"]}]
        first = helper.prepare(self.data, self.d, self.catalog)
        self.catalog["icons"] = [dict(name="example--"+first["icons"][0]["name"],category="communication",project="example")]
        self.assertEqual(self.classify(label="新名称", category="general"), "communication")
        self.data["link"] = "https://www.figma.com/design/AnotherExample/Demo"
        second = helper.prepare(self.data, self.d, self.catalog)
        self.assertEqual(first["project"], second["project"])
        self.assertNotEqual(first["icons"][0]["name"], second["icons"][0]["name"])

    def test_no_silent_default_or_ambiguous_guess(self):
        self.catalog["icons"] = [dict(name="one",label="多义",category="communication"),dict(name="two",label="多义",category="general")]
        for label in ["图标 001", "多义"]:
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, "22:1.*" + label):
                self.classify(label=label)
        with self.assertRaisesRegex(ValueError,"分类"):
            self.classify(label="搜索",category="wrong-id")

    def test_cli_category_counts(self):
        (self.d / "tools").mkdir()
        shutil.copyfile(ROOT / "tools/ingest.py", self.d / "tools/ingest.py")
        (self.d / "catalog.json").write_text(json.dumps(self.catalog))
        self.data["nodes"][1].update(category="general")
        inventory = self.d / "inventory.json"
        inventory.write_text(json.dumps(self.data))
        (self.d / "image-scan.json").write_text(json.dumps(dict(scanVersion=2,rootId="15:24", scanned=2,
            candidates=[], total=0, nextOffset=None)))
        result = subprocess.run([sys.executable, helper.__file__, str(inventory), "--repo", str(self.d), "--out", str(self.d/"ready")], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout.splitlines()[-1])["categoryCounts"], {"communication":1,"general":1})

    def test_optional_project_resolves_existing_file_menu_before_title(self):
        first = helper.prepare(self.data,self.d,self.catalog)
        self.catalog["projects"] = [first["project"]]
        del self.data["project"]
        self.data["fileName"] = "另一份文件名"
        self.assertEqual(helper.prepare(self.data,self.d,self.catalog)["project"], first["project"])

    def test_optional_project_uses_filename_then_decoded_link_title(self):
        del self.data["project"]
        self.data["fileName"] = "Example Studio"
        self.catalog["projects"] = [{"id":"studio","label":"EXAMPLE STUDIO"}]
        self.assertEqual(helper.prepare(self.data,self.d,self.catalog)["project"],self.catalog["projects"][0])
        self.data["fileName"] = "Frame 123"
        self.data["link"] = "https://www.figma.com/design/DemoKey/branch/ExampleBranch/%E8%AE%BE%E8%AE%A1%E5%B7%A5%E5%85%B7?node-id=3-1"
        self.assertEqual(helper.prepare(self.data,self.d,self.catalog)["project"]["label"], "设计工具")

    def test_unresolved_project_title_requests_ai_context(self):
        del self.data["project"]
        for tail in ["", "/Untitled", "/Frame-123", "/%E9%80%9A%E7%94%A8"]:
            self.data["link"] = "https://www.figma.com/design/DemoKey" + tail
            with self.subTest(tail=tail), self.assertRaisesRegex(ValueError, "项目名称"):
                helper.prepare(self.data,self.d,self.catalog)

    def test_private_source_link_cannot_be_published_in_metadata(self):
        for place in ("project", "label", "tags"):
            data = json.loads(json.dumps(self.data))
            url = data["link"]
            if place == "project":
                data["project"] = url
            else:
                data["nodes"][0][place] = [url] if place == "tags" else url
            with self.subTest(place=place), self.assertRaisesRegex(ValueError, "链接"):
                helper.prepare(data, self.d, self.catalog)
