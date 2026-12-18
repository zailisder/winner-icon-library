"""Run the team command against a throwaway remote, with no user-level skills."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class TeamImportTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.repo = self.temp / "designer"
        self.repo.mkdir()
        self.remote = self.temp / "origin.git"
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                        GIT_ALLOW_PROTOCOL="file", HOME=str(self.temp))
        self.git("init", "-b", "main")
        self.git("init", "--bare", "-b", "main", str(self.remote))
        self.git("config", "user.name", "test")
        self.git("config", "user.email", "team@example.invalid")
        for folder in ("tools", "web", ".agents"):
            shutil.copytree(ROOT / folder, self.repo / folder, ignore=shutil.ignore_patterns("__pycache__"))
        for file in ("NOTICE.txt", "winner-icons.js", ".gitignore", "AGENTS.md"):
            shutil.copyfile(ROOT / file, self.repo / file)
        categories = json.loads((ROOT / "catalog.json").read_text())["categories"]
        (self.repo / "catalog.json").write_text(json.dumps(dict(categories=categories, icons=[])))
        self.git("add", ".")
        self.git("commit", "-m", "initial")
        self.git("remote", "add", "origin", str(self.remote))
        self.git("push", "-u", "origin", "main")
        self.start = self.git("rev-parse", "HEAD")
        self.svg = self.temp / "001.svg"
        self.svg.write_bytes((ROOT / "icons/communication/chat.svg").read_bytes())
        self.inventory = self.temp / "inventory.json"
        self.inventory.write_text(json.dumps({
            "link": "https://www.figma.com/design/TestFileKey/Example?node-id=3-4",
            "project": "采购助手", "projectId": "buy",
            "nodes": [{"id": "3:4", "label": "对话", "group": "沟通交流", "file": self.svg.name}]
        }))

        self.scan = self.temp / "image-scan.json"
        self.record_scan()

    def record_scan(self, *ids):
        self.scan.write_text(json.dumps(dict(scanVersion=2,rootId="3:4", scanned=12, total=len(ids), nextOffset=None,
            candidates=[dict(id=i, reason="export") for i in ids])))

    def git(self, *args, cwd=None):
        return subprocess.check_output(["git", *args], cwd=cwd or self.repo, text=True,
                                       env=self.env, stderr=subprocess.PIPE).strip()

    def run_import(self, *args, ok=True, local_only=True):
        # Only the URL allowlist is stubbed. Git itself is restricted to local files.
        if "--sync" in args and "--review" not in args:
            args = (*args, "--review", self.run_import()["review"])
        cmd = [sys.executable, "tools/import_figma.py"]
        if local_only:
            cmd = [sys.executable, "-c", "import sys; sys.path.insert(0, 'tools'); "
                   "import import_figma as f; f.check_origin = lambda: None; f.main()"]
        result = subprocess.run(cmd + [str(self.inventory), *args], cwd=self.repo,
                                text=True, capture_output=True, env=self.env, timeout=30)
        self.assertEqual(result.returncode == 0, ok, result.stderr + result.stdout)
        if ok:
            return json.loads(result.stdout.splitlines()[-1])
        return result.stderr + result.stdout

    def test_preview_rebuilds_offline_menu_without_mutating_checkout(self):
        report = self.run_import(local_only=False)
        self.assertEqual(report["categoryCounts"], {"communication": 1})
        self.assertTrue(Path(report["preview"]).is_file())
        self.assertTrue(Path(report["file"]).is_file())
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=self.remote), self.start)

    def test_sync_duplicate_and_developer_pull(self):
        consumer = self.temp / "consumer"
        self.git("clone", str(self.remote), str(consumer))
        result = self.run_import("--sync", "--base", self.start)
        new = self.git("rev-parse", "HEAD")
        self.assertNotEqual(new, self.start)
        self.assertEqual(result["pushed"], new)
        self.git("pull", "--ff-only", cwd=consumer)
        self.assertEqual((consumer / "index.html").read_bytes(), Path(result["preview"]).read_bytes())
        catalog = json.loads((consumer / "catalog.json").read_text())
        self.assertEqual(catalog["projects"], [{"id":"buy", "label":"采购助手"}])
        icon, = catalog["icons"]
        self.assertEqual(icon["project"], "buy")
        ai = json.loads((consumer / "ai/index.json").read_text())
        project, = ai["projects"]
        self.assertEqual(project["id"], "buy")
        row, = json.loads((consumer / project["file"]).read_text())
        self.assertEqual(row[0], "icons/communication/" + icon["name"] + ".svg")
        self.assertEqual(ai["intents"], {})
        self.assertTrue((consumer / "icons/communication" / (icon["name"] + ".svg")).is_file())
        self.assertNotIn("TestFileKey", json.dumps(catalog))
        repeat = self.run_import("--sync", "--base", new)
        self.assertEqual(repeat["changed"], 0)
        self.assertEqual(self.git("rev-parse", "HEAD"), new)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_push_denied_leaves_no_local_commit_and_preserves_preview(self):
        hook = self.remote / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        self.run_import("--sync", "--base", self.start, ok=False)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.start)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertTrue(list(self.temp.glob("winner-*/index.html")))
        self.assertTrue(list(self.temp.glob("winner-*/*.winner.json")))

    def test_wrong_origin_and_stale_export_do_not_publish(self):
        self.assertIn("origin", self.run_import("--sync", "--base", self.start, ok=False, local_only=False))
        self.assertIn("基线", self.run_import("--sync", "--base", "0"*40, ok=False))
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=self.remote), self.start)

    def test_remote_updated_during_export_is_not_overwritten(self):
        other = self.temp / "other"
        self.git("clone", str(self.remote), str(other))
        self.git("-c", "user.name=test", "-c", "user.email=test@example.invalid",
                 "commit", "--allow-empty", "-m", "intervening", cwd=other)
        self.git("push", cwd=other)
        self.assertIn("远端", self.run_import("--sync", "--base", self.start, ok=False))
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=self.remote), self.git("rev-parse", "HEAD", cwd=other))
        self.assertEqual(self.git("rev-parse", "HEAD"), self.start)


    def test_changed_export_cannot_publish_using_earlier_preview(self):
        first = self.run_import()
        self.svg.write_bytes((ROOT / "icons/arrows/arrow-left.svg").read_bytes())
        log = self.run_import("--sync", "--base", self.start, "--review", first["review"], ok=False)
        self.assertIn("与预览不一致", log)
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=self.remote), self.start)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_mixed_export_and_common_images_reach_a_second_checkout(self):
        import base64
        consumer = self.temp / "developer"
        self.git("clone", str(self.remote), str(consumer))
        png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAMAAAACCAYAAACddGYaAAAAEklEQVR4AWL6z8DwH4aZGJAAAAAA//+GpNPhAAAABklEQVQDAHTzBf+1yIrkAAAAAElFTkSuQmCC")
        (self.temp / "bg.png").write_bytes(png)
        data = json.loads(self.inventory.read_text())
        data["nodes"].append(dict(id="3:5", label="首页背景", file="bg.png"))
        self.inventory.write_text(json.dumps(data))
        self.record_scan("3:5")
        result = self.run_import("--sync", "--base", self.start)
        self.assertEqual((result["iconCount"], result["imageCount"], result["changed"]), (1,1,2))
        self.assertEqual(result["imageCategoryCounts"], {"backgrounds":1})
        self.assertEqual(result["densitySources"], {"upscaled":2})
        data["nodes"] = [dict(id="3:6", label="缺省图", file="bg.png")]
        data["projectId"] = "common"
        data.pop("project")
        self.inventory.write_text(json.dumps(data))
        self.record_scan("3:6")
        second = self.run_import("--sync", "--base", result["pushed"])
        self.assertEqual(second["changed"], 1)
        subprocess.run([sys.executable, "tools/sync.py"], cwd=consumer,
                       env=self.env, check=True, capture_output=True, timeout=30)
        catalog = json.loads((consumer / "catalog.json").read_text())
        self.assertEqual([entry["id"] for entry in catalog["projects"]], ["buy"])
        self.assertEqual([row.get("project","common") for row in catalog["images"]], ["buy", "common"])
        for entry in catalog["images"]:
            self.assertEqual((consumer / entry["path"]).read_bytes(), png)
            self.assertEqual(entry["scale"], 1)
            self.assertEqual(set(entry["scales"]), {"1","2","4"})
            for scale, variant in entry["scales"].items():
                self.assertEqual((variant["width"],variant["height"]), (3*int(scale),2*int(scale)))
                self.assertEqual((consumer/variant["path"]).stat().st_size,variant["bytes"])
        self.assertEqual((consumer / "index.html").read_bytes(), Path(second["preview"]).read_bytes())
        self.assertEqual(self.git("status", "--porcelain", cwd=consumer), "")

    def test_missing_scan_and_omitted_exports_block_an_svg_only_batch(self):
        self.scan.unlink()
        self.assertIn("image-scan.json", self.run_import(ok=False))
        self.record_scan("3:4", "3:5", "3:6", "3:7", "3:8")
        log = self.run_import("--sync","--base",self.start,"--review","not-reviewed",ok=False)
        self.assertIn("图片漏导", log)
        self.assertIn("3:4", log)
        self.assertIn("3:8", log)
        self.assertEqual(self.git("rev-parse","HEAD",cwd=self.remote),self.start)
        self.assertFalse(list(self.temp.glob("winner-*/*.winner.json")))

    def test_review_binds_the_complete_scope_and_skip_list(self):
        self.record_scan("3:5")
        data = json.loads(self.inventory.read_text())
        data["skippedImages"] = [{"id":"3:5","reason":"private","detail":"个人头像"}]
        self.inventory.write_text(json.dumps(data))
        first = self.run_import()
        self.assertEqual(first["imageAudit"]["skipped"], 1)
        data["skippedImages"][0]["detail"] = "客户头像"
        self.inventory.write_text(json.dumps(data))
        self.assertIn("与预览不一致",self.run_import("--sync","--base",self.start,
                                               "--review",first["review"],ok=False))

    def test_explicit_icons_only_needs_scope_and_reason(self):
        self.scan.unlink()
        data = json.loads(self.inventory.read_text())
        data["scope"] = "icons-only"
        self.inventory.write_text(json.dumps(data))
        self.assertIn("scopeReason", self.run_import(ok=False))
        data["scopeReason"] = "只要 SVG，不导出图片"
        self.inventory.write_text(json.dumps(data))
        self.assertEqual(self.run_import()["imageAudit"]["scope"],"icons-only")

    def test_only_an_actual_small_vector_can_be_covered_by_the_same_svg(self):
        self.record_scan("3:4")
        scan = json.loads(self.scan.read_text())
        node = scan["candidates"][0]
        node.update(width=16, height=16, iconSizedVector=True)
        self.scan.write_text(json.dumps(scan))
        self.assertEqual(self.run_import()["imageAudit"]["coveredBySvg"], 1)
        for changes in (dict(width=100), dict(id="3:5"), dict(reason="fill")):
            bad = dict(scan, candidates=[dict(node, **changes)])
            self.scan.write_text(json.dumps(bad))
            self.assertIn("图片漏导", self.run_import(ok=False))

    def test_scan_cannot_omit_a_page_or_use_a_different_frame(self):
        scan = json.loads(self.scan.read_text())
        for updates in (dict(scanVersion=2,rootId="5:2"), dict(total=8, nextOffset=4), dict(offset=1), dict(scanned=0)):
            self.scan.write_text(json.dumps(dict(scan, **updates)))
            self.assertIn("扫描", self.run_import(ok=False))

    def test_same_node_can_deliver_svg_and_png_but_motion_requires_original(self):
        import base64
        (self.temp / "logo.png").write_bytes(base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAMAAAACCAYAAACddGYaAAAAEklEQVR4AWL6z8DwH4aZGJAAAAAA//+GpNPhAAAABklEQVQDAHTzBf+1yIrkAAAAAElFTkSuQmCC"))
        data = json.loads(self.inventory.read_text())
        data["nodes"].append(dict(id="3:4",file="logo.png",label="品牌标识"))
        self.inventory.write_text(json.dumps(data))
        self.record_scan("3:4")
        self.assertEqual(self.run_import()["imageAudit"]["exported"],1)
        for fmt in ("gif","mp4"):
            scan = json.loads(self.scan.read_text())
            scan["candidates"][0].update(requiredFormat=fmt)
            self.scan.write_text(json.dumps(scan))
            self.assertIn(fmt.upper(), self.run_import(ok=False))

    def test_stale_motion_scan_and_conflicting_duplicates_cannot_publish(self):
        self.record_scan("3:5")
        scan = json.loads(self.scan.read_text())
        for changes in (dict(scanVersion=1), dict(unverifiedSourceCount=1),
                        dict(formatConflictCount=1)):
            self.scan.write_text(json.dumps(dict(scan, **changes)))
            self.assertIn("扫描",self.run_import(ok=False))
        data = json.loads(self.inventory.read_text())
        data.update(skippedImages=[dict(id="3:5",reason="duplicate",duplicateOf="3:6",detail="重复素材")])
        self.inventory.write_text(json.dumps(data))
        scan["candidates"][0].update(formatConflict=True,requiredFormats=["gif","mp4"])
        self.scan.write_text(json.dumps(scan))
        self.assertIn("动态格式",self.run_import(ok=False))
