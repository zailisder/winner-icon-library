import json
from pathlib import Path
import tempfile
import unittest

from tools.ingest import ingest


SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20"><path d="M0 0h4" stroke="currentColor"/></svg>'


class ImportTest(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.inbox = self.root / "inbox"
        self.inbox.mkdir()
        self.catalog = self.root / "catalog.json"
        self.catalog.write_text(json.dumps({
            "categories": [{"id": "general"}, {"id": "files"}],
            "icons": [{"name": "search", "category": "general", "collection": "original"}]
        }))

    def bundle(self, *items):
        path = self.inbox / "design.winner.json"
        path.write_text(json.dumps({"version": 1, "icons": items}))
        return path

    def icon(self, **updates):
        return dict({"name": "my-icon", "category": "general", "label": "我的图标", "svg": SVG}, **updates)

    def test_bundle_round_trip_and_update(self):
        path = self.bundle(self.icon())
        before = self.catalog.read_bytes()
        self.assertEqual(ingest(path, self.root, dry_run=True), 1)
        self.assertEqual(before, self.catalog.read_bytes())
        self.assertEqual(ingest(path, self.root), 1)
        self.assertEqual(ingest(self.inbox, self.root), 0)
        self.assertEqual((self.root / "icons/general/my-icon.svg").read_text().strip(), SVG)
        self.assertEqual(json.loads(self.catalog.read_text())["icons"][-1]["collection"], "custom")
        self.bundle(self.icon(label="更新"))
        self.assertEqual(ingest(path, self.root), 1)
        self.assertEqual(json.loads(self.catalog.read_text())["icons"][-1]["label"], "更新")

    def test_plain_svg_in_category(self):
        (self.inbox / "files").mkdir()
        (self.inbox / "files/doc.svg").write_text(SVG)
        self.assertEqual(ingest(self.inbox, self.root), 1)
        self.assertTrue((self.root / "icons/files/doc.svg").exists())

    def test_reject_entire_batch(self):
        for invalid in [self.icon(name="search"), self.icon(name="../bad"), self.icon(category="../general"), self.icon(name="first")]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                ingest(self.bundle(self.icon(name="first"), invalid), self.root)
            self.assertFalse((self.root / "icons").exists())

    def test_reject_unsafe_svg(self):
        for markup in ['<script/>','<image href="https://example.com/p"/>','<path onload="x"/>','<use href="//example.com/x"/>','<path fill="url(//example.com/x)"/>','<foreignObject/>','<style/>','<path style="fill:red;background:url(foo)"/>']:
            with self.subTest(markup=markup), self.assertRaises(ValueError):
                ingest(self.bundle(self.icon(svg=SVG.replace("</svg>", markup + "</svg>"))), self.root)

    def test_deny_symlink_destination(self):
        (self.root / "icons").symlink_to(self.inbox, target_is_directory=True)
        with self.assertRaises(ValueError):
            ingest(self.bundle(self.icon()), self.root)
        self.assertFalse((self.inbox / "general").exists())

    def test_preserves_gradient_and_figma_mask(self):
        body = '<!-- From a design tool --><defs><linearGradient id="a"><stop offset="0" stop-color="#fff"/></linearGradient></defs><mask id="b" style="mask-type:alpha"><rect width="20" height="20"/></mask><path mask="url(#b)" fill="url(#a)" d="M0 0h4"/>'
        ingest(self.bundle(self.icon(svg=SVG.replace("</svg>", body + "</svg>"))), self.root)
        result = (self.root / "icons/general/my-icon.svg").read_text()
        self.assertIn('mask="url(#b)" fill="url(#a)"', result)

    def test_preserves_existing_custom_metadata_on_rerun(self):
        package = self.bundle(self.icon())
        ingest(package, self.root)
        catalog = json.loads(self.catalog.read_text())
        catalog["icons"][-1]["previewOnDark"] = True
        self.catalog.write_text(json.dumps(catalog))
        self.assertEqual(ingest(package, self.root), 0)
        self.assertTrue(json.loads(self.catalog.read_text())["icons"][-1]["previewOnDark"])

    def project_bundle(self, project, *icons, filename="project.winner.json"):
        path = self.inbox / filename
        path.write_text(json.dumps({"version": 1, "project": project, "icons": icons}))
        return path

    def test_projects_keep_shared_icon_names_separate(self):
        original = json.loads(self.catalog.read_text())["icons"][0]
        for key, label in [("team-a", "项目甲"), ("team-b", "项目乙")]:
            self.project_bundle({"id": key, "label": label}, self.icon(name="search"), filename=key + ".winner.json")
        self.assertEqual(ingest(self.inbox, self.root), 2)
        self.assertEqual(ingest(self.inbox, self.root), 0)
        data = json.loads(self.catalog.read_text())
        self.assertEqual(data["icons"][0], original)
        self.assertEqual(data["projects"], [{"id":"team-a","label":"项目甲"},{"id":"team-b","label":"项目乙"}])
        for row in data["icons"][1:]:
            self.assertEqual(row["name"], row["project"] + "--search")
            self.assertTrue((self.root / "icons/general" / (row["name"] + ".svg")).exists())

    def test_project_rename_and_icon_update(self):
        project = {"id":"kit","label":"第一版"}
        path = self.project_bundle(project, self.icon())
        ingest(path, self.root)
        project["label"] = "第二版"
        self.project_bundle(project, self.icon())
        before = self.catalog.read_bytes()
        ingest(path, self.root, dry_run=True)
        self.assertEqual(self.catalog.read_bytes(), before)
        ingest(path, self.root)
        self.assertEqual(json.loads(self.catalog.read_text())["projects"], [project])
        self.project_bundle(project, self.icon(label="新图标名"))
        self.assertEqual(ingest(path, self.root), 1)
        self.assertEqual(ingest(path, self.root), 0)
        self.assertEqual(json.loads(self.catalog.read_text())["icons"][-1]["label"], "新图标名")

    def test_bad_projects_and_empty_package(self):
        for key in ["", "common", "Team", "a--b", "-bad", "bad-", "x/y", "x"*41]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                ingest(self.project_bundle({"id":key,"label":"无效"}, self.icon()), self.root)
        for reserved in ("通用图标", "通用图片", "全部图标", "全部图片"):
            with self.subTest(reserved=reserved), self.assertRaises(ValueError):
                ingest(self.project_bundle({"id":"reserved","label":reserved}, self.icon()), self.root)
        for bad in [None, "title", {"id":"ok","label":" "}, {"id":"ok","label":1}]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                ingest(self.project_bundle(bad, self.icon()), self.root)
        before = self.catalog.read_bytes()
        self.assertEqual(ingest(self.project_bundle({"id":"ok","label":"空项目"}), self.root), 0)
        self.assertEqual(self.catalog.read_bytes(), before)

    def test_duplicate_labels_and_common_cannot_overwrite_project(self):
        ingest(self.project_bundle({"id":"alpha","label":"测试项目"}, self.icon()), self.root)
        before = self.catalog.read_bytes()
        with self.assertRaises(ValueError):
            ingest(self.project_bundle({"id":"beta","label":" 测试项目 "}, self.icon()), self.root)
        with self.assertRaises(ValueError):
            ingest(self.bundle(self.icon(name="alpha--my-icon")), self.root)
        self.assertEqual(self.catalog.read_bytes(), before)
