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
