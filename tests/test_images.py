import base64
import importlib.util
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

from tools.ingest import ingest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".agents/skills/winner-icon-sync/scripts/prepare.py"
# Three 3×2 red tiles, exported by a browser canvas.
SAMPLES = {
    "png": "iVBORw0KGgoAAAANSUhEUgAAAAMAAAACCAYAAACddGYaAAAAEklEQVR4AWL6z8DwH4aZGJAAAAAA//+GpNPhAAAABklEQVQDAHTzBf+1yIrkAAAAAElFTkSuQmCC",
    "jpg": "/9j/4AAQSkZJRgABAQAAAQABAAD/4gHYSUNDX1BST0ZJTEUAAQEAAAHIAAAAAAQwAABtbnRyUkdCIFhZWiAH4AABAAEAAAAAAABhY3NwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAQAA9tYAAQAAAADTLQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAlkZXNjAAAA8AAAACRyWFlaAAABFAAAABRnWFlaAAABKAAAABRiWFlaAAABPAAAABR3dHB0AAABUAAAABRyVFJDAAABZAAAAChnVFJDAAABZAAAAChiVFJDAAABZAAAAChjcHJ0AAABjAAAADxtbHVjAAAAAAAAAAEAAAAMZW5VUwAAAAgAAAAcAHMAUgBHAEJYWVogAAAAAAAAb6IAADj1AAADkFhZWiAAAAAAAABimQAAt4UAABjaWFlaIAAAAAAAACSgAAAPhAAAts9YWVogAAAAAAAA9tYAAQAAAADTLXBhcmEAAAAAAAQAAAACZmYAAPKnAAANWQAAE9AAAApbAAAAAAAAAABtbHVjAAAAAAAAAAEAAAAMZW5VUwAAACAAAAAcAEcAbwBvAGcAbABlACAASQBuAGMALgAgADIAMAAxADb/2wBDAAMCAgICAgMCAgIDAwMDBAYEBAQEBAgGBgUGCQgKCgkICQkKDA8MCgsOCwkJDRENDg8QEBEQCgwSExIQEw8QEBD/2wBDAQMDAwQDBAgEBAgQCwkLEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBD/wAARCAACAAMDASIAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAAAAj/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/8QAFQEBAQAAAAAAAAAAAAAAAAAABwn/xAAUEQEAAAAAAAAAAAAAAAAAAAAA/9oADAMBAAIRAxEAPwCdAAYqm//Z",
    "webp": "UklGRh4CAABXRUJQVlA4WAoAAAAgAAAAAgAAAQAASUNDUMgBAAAAAAHIAAAAAAQwAABtbnRyUkdCIFhZWiAH4AABAAEAAAAAAABhY3NwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAQAA9tYAAQAAAADTLQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAlkZXNjAAAA8AAAACRyWFlaAAABFAAAABRnWFlaAAABKAAAABRiWFlaAAABPAAAABR3dHB0AAABUAAAABRyVFJDAAABZAAAAChnVFJDAAABZAAAAChiVFJDAAABZAAAAChjcHJ0AAABjAAAADxtbHVjAAAAAAAAAAEAAAAMZW5VUwAAAAgAAAAcAHMAUgBHAEJYWVogAAAAAAAAb6IAADj1AAADkFhZWiAAAAAAAABimQAAt4UAABjaWFlaIAAAAAAAACSgAAAPhAAAts9YWVogAAAAAAAA9tYAAQAAAADTLXBhcmEAAAAAAAQAAAACZmYAAPKnAAANWQAAE9AAAApbAAAAAAAAAABtbHVjAAAAAAAAAAEAAAAMZW5VUwAAACAAAAAcAEcAbwBvAGcAbABlACAASQBuAGMALgAgADIAMAAxADZWUDggMAAAANABAJ0BKgMAAgABQCYloAJ0ugH4AAOwAP7y63/82BXNc+/3/9Lg/S4P0uD/0pAAAA=="
}
SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 2 2"><circle r="1"/></svg>'


class ImageImports(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.catalog = self.root/"catalog.json"
        self.catalog.write_text(json.dumps({"categories":[{"id":"general"}], "icons":[]}))
        self.package = self.root/"batch.winner.json"
        self.project = dict(id="design", label="设计系统")

    def image(self, fmt="png", **updates):
        return dict(dict(name="cover", label="封面", category="banners", format=fmt, tags=["首页"], data=SAMPLES[fmt]), **updates)

    def write(self, images, **fields):
        self.package.write_text(json.dumps(dict(version=1, project=self.project, images=images, **fields)))

    def test_each_format_and_same_node_update(self):
        for fmt in SAMPLES:
            with self.subTest(fmt=fmt):
                self.write([self.image(fmt)])
                self.assertEqual(ingest(self.package,self.root), 1)
                row = json.loads(self.catalog.read_text())["images"][0]
                self.assertEqual((row["width"],row["height"],row["project"]),(3,2,"design"))
                self.assertEqual(row["path"],"images/banners/design--cover."+fmt)
                blob = base64.b64decode(SAMPLES[fmt])
                self.assertEqual(row["bytes"],len(blob))
                self.assertEqual((self.root/row["path"]).read_bytes(),blob)
                self.assertEqual(set(row["scales"]),{"1","2","4"})
                self.assertEqual(len(list((self.root/"images/banners").iterdir())),3)
                self.assertEqual(ingest(self.package,self.root),0)

    def test_common_images_only(self):
        self.project = dict(id="common",label="通用")
        self.write([self.image()])
        self.assertEqual(ingest(self.package,self.root),1)
        data = json.loads(self.catalog.read_text())
        self.assertEqual(data.get("projects",[]),[])
        self.assertEqual(data["images"][0]["name"],"cover")
        self.write([self.image()],icons=[dict(name="tool",category="general",label="工具",svg=SVG)])
        with self.assertRaises(ValueError): ingest(self.package,self.root)
        self.assertFalse((self.root/"icons").exists())

    def test_invalid_images_reject_whole_mixed_package(self):
        before = self.catalog.read_bytes()
        png = base64.b64decode(SAMPLES["png"])
        header = png[12:16]+struct.pack(">II", 32000,12000)+png[24:29]
        bad_size = png[:12]+header+struct.pack(">I",zlib.crc32(header))+png[33:]
        for invalid in [self.image(name="../x"),self.image(category="../x"),self.image(data="junk!"),
                        self.image(format="webp"), self.image(data=base64.b64encode(bad_size).decode()),
                        self.image(data=base64.b64encode(png[:-16]).decode())]:
            self.write([invalid],icons=[dict(name="tool",category="general",label="工具",svg=SVG)])
            with self.subTest(field=invalid["name"]), self.assertRaises(ValueError): ingest(self.package,self.root)
        self.assertEqual(self.catalog.read_bytes(),before)
        self.assertFalse((self.root/"icons").exists())
        self.assertFalse((self.root/"images").exists())

    def test_prepare_cli_classifies_mixed_and_common_images(self):
        (self.root/"tools").mkdir()
        shutil.copy(ROOT/"tools/ingest.py",self.root/"tools/ingest.py")
        shutil.copy(ROOT/"tools/images.py",self.root/"tools/images.py")
        (self.root/"图示.svg").write_text(SVG)
        (self.root/"横幅.png").write_bytes(base64.b64decode(SAMPLES["png"]))
        (self.root/"风景.jpeg").write_bytes(base64.b64decode(SAMPLES["jpg"]))
        (self.root/"纸纹.webp").write_bytes(base64.b64decode(SAMPLES["webp"]))
        data = dict(link="https://www.figma.com/design/ExampleFile/Demo",project="示例",
                    nodes=[dict(id="1:1",file="图示.svg",label="搜索",category="general"),
                           dict(id="1:2",file="横幅.png",label="一",group="素材/横幅广告",previewOnDark=True),
                           dict(id="1:3",file="风景.jpeg",label="摄影图片"),
                           dict(id="1:4",file="纸纹.webp",label="三",tags=["纹理"])])
        inventory = self.root/"inventory.json"
        (self.root/"image-scan.json").write_text(json.dumps(dict(scanVersion=2,rootId="1:0", scanned=10,
            candidates=[dict(id=n["id"],reason="export") for n in data["nodes"][1:]], total=3,nextOffset=None)))
        cmd = [sys.executable,str(SCRIPT),str(inventory),"--repo",str(self.root),"--out",str(self.root/"ready")]
        inventory.write_text(json.dumps(data))
        def run():
            result=subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            return json.loads(result.stdout.splitlines()[-1])
        summary = run()
        self.assertEqual((summary["count"],summary["iconCount"],summary["imageCount"]),(4,1,3))
        self.assertEqual(summary["imageCategoryCounts"],{"banners":1,"photos":1,"textures":1})
        self.assertEqual(summary["categoryCounts"],{"general":1})
        self.assertEqual(ingest(Path(summary["file"]),self.root),4)
        self.assertTrue(json.loads(self.catalog.read_text())["images"][0]["previewOnDark"])
        data.update(projectId="common",nodes=data["nodes"][1:])
        inventory.write_text(json.dumps(data))
        common=run()
        self.assertEqual((common["project"]["id"],common["count"]),("common",3))
        self.assertEqual(ingest(Path(common["file"]),self.root),3)

    def test_image_destination_symlink_and_duplicate_are_atomic(self):
        sink = self.root/"elsewhere"
        sink.mkdir()
        (self.root/"images").symlink_to(sink,target_is_directory=True)
        self.write([self.image()])
        with self.assertRaisesRegex(ValueError,"符号链接"): ingest(self.package,self.root)
        self.assertEqual(list(sink.iterdir()),[])
        (self.root/"images").unlink()
        self.write([self.image(),self.image("jpg")])
        with self.assertRaisesRegex(ValueError,"冲突"): ingest(self.package,self.root)
        self.assertFalse((self.root/"images").exists())

    def test_project_scope_dry_run_and_unchanged_rerun(self):
        self.write([self.image()])
        before = self.catalog.read_bytes()
        self.assertEqual(ingest(self.package,self.root,dry_run=True),1)
        self.assertEqual(self.catalog.read_bytes(),before)
        ingest(self.package,self.root)
        self.project = dict(id="second",label="另一个项目")
        self.write([self.image()])
        ingest(self.package,self.root)
        self.assertEqual(ingest(self.package,self.root),0)
        data = json.loads(self.catalog.read_text())
        self.assertEqual([v["name"] for v in data["images"]],["design--cover","second--cover"])
        self.assertEqual(len(data["imageCategories"]),8)
        self.assertEqual(len(data["projects"]),2)

    def test_structural_validation_for_each_format(self):
        from tools.images import image_dimensions
        for fmt, sample in SAMPLES.items():
            data = base64.b64decode(sample)
            for malformed in [data[:-1],data+b"trailing",data[:25]]:
                with self.subTest(fmt=fmt), self.assertRaises(ValueError):
                    image_dimensions(malformed,fmt)

    def test_preflight_preserves_image_category_and_reports_unclassified(self):
        spec = importlib.util.spec_from_file_location("prepare_images",SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        node = dict(id="11:2",file="img.png",label="花纹")
        inventory = dict(link="https://www.figma.com/design/ExampleFile/Demo",nodes=[node],projectId="common")
        (self.root/"img.png").write_bytes(base64.b64decode(SAMPLES["png"]))
        data = json.loads(self.catalog.read_text())
        first = module.prepare(inventory,self.root,data)
        self.package.write_text(json.dumps(first))
        ingest(self.package,self.root)
        node.update(label="已更名",category="photos")
        updated = module.prepare(inventory,self.root,json.loads(self.catalog.read_text()))
        self.assertEqual(updated["images"][0]["category"],"textures")
        self.assertEqual(first["images"][0]["name"],updated["images"][0]["name"])
        del node["category"]
        with self.assertRaisesRegex(ValueError,"分类待确认"):
            module.prepare(inventory,self.root,data)
        node.update(file="img.svg")
        (self.root/"img.svg").write_text(SVG)
        with self.assertRaisesRegex(ValueError,"纯图片"):
            module.prepare(inventory,self.root,data)
