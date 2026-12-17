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
        result = self.run_import("--sync", "--base", self.start)
        self.assertEqual((result["iconCount"], result["imageCount"], result["changed"]), (1,1,2))
        self.assertEqual(result["imageCategoryCounts"], {"backgrounds":1})
        data["nodes"] = [dict(id="3:6", label="缺省图", file="bg.png")]
        data["projectId"] = "common"
        data.pop("project")
        self.inventory.write_text(json.dumps(data))
        second = self.run_import("--sync", "--base", result["pushed"])
        self.assertEqual(second["changed"], 1)
        subprocess.run([sys.executable, "tools/sync.py"], cwd=consumer,
                       env=self.env, check=True, capture_output=True, timeout=30)
        catalog = json.loads((consumer / "catalog.json").read_text())
        self.assertEqual([entry["id"] for entry in catalog["projects"]], ["buy"])
        self.assertEqual([row.get("project","common") for row in catalog["images"]], ["buy", "common"])
        for entry in catalog["images"]:
            self.assertEqual((consumer / entry["path"]).read_bytes(), png)
        self.assertEqual((consumer / "index.html").read_bytes(), Path(second["preview"]).read_bytes())
        self.assertEqual(self.git("status", "--porcelain", cwd=consumer), "")
