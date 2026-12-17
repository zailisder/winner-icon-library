"""Build a Figma inventory in isolation. Only --sync with a matching base publishes."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import sync
from ingest import ingest

ROOT = Path(__file__).resolve().parents[1]
PREPARE = ROOT / ".agents/skills/winner-icon-sync/scripts/prepare.py"


def check_origin():
    expected = r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)zailisder/winner-icon-library(?:\.git)?/?"
    for options in ((), ("--push",)):
        remote = sync.git("remote", "get-url", *options, "--all", "origin")
        if not re.fullmatch(expected, remote, re.IGNORECASE):
            raise RuntimeError("origin 必须唯一指向 zailisder/winner-icon-library，请核对拉取和推送地址")


def remote_head():
    return sync.git("ls-remote", "--exit-code", "origin", "refs/heads/main").split()[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path, help="仓库外本批次的 inventory.json")
    parser.add_argument("--sync", action="store_true", help="预检、构建并安全推送到 GitHub main")
    parser.add_argument("--base", help="导出开始前的 Git 提交编号，推送时必填")
    parser.add_argument("--review", help="已核对的预览结果中的 review 摘要，推送时必填")
    args = parser.parse_args()
    source = args.inventory.resolve(strict=True)
    if source.is_relative_to(ROOT):
        parser.error("原始清单必须放在仓库外的本次临时目录中")
    sync.check_main()
    base = sync.git("rev-parse", "HEAD")
    if args.sync:
        check_origin()
        if args.base != base:
            parser.error("导出基线与本地不一致，请核对目标图标后重新导入")
        if remote_head() != base:
            parser.error("远端已更新，请先检查同一项目的冲突并使用最新目录重建")
    output = Path(tempfile.mkdtemp(prefix="winner-", dir=source.parent))
    result = subprocess.run([sys.executable, str(PREPARE), str(source), "--repo", str(ROOT),
                             "--out", str(output)], cwd=ROOT, stdout=subprocess.PIPE,
                            text=True, encoding="utf-8", check=True)
    report = json.loads(result.stdout.splitlines()[-1])
    package = Path(report["file"])
    # Bind the scan, exclusions, original files and classifications to this specific Git tree.
    report["review"] = hashlib.sha256((base + report["imageAudit"]["digest"]).encode("ascii")
                                      + package.read_bytes()).hexdigest()
    if args.sync and args.review != report["review"]:
        parser.error("当前素材包与预览不一致或缺少预览摘要，请重新预检")
    report["changed"] = ingest(package, ROOT, dry_run=True)
    preview = output / "index.html"
    print(f"本次素材包与离线预览的输出目录为 {output}", flush=True)
    commit = sync.commit_batch({package: (package, None)}, preview=preview,
                               push_base=base if args.sync else None)
    report.update(preview=str(preview), pushed=None)
    if args.sync:
        if remote_head() != (commit or base):
            raise RuntimeError("远端版本发生变化，需核实本次提交 " + (commit or base))
        report["pushed"] = commit
        report["verifiedHead"] = commit or base
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit("素材导入未完成，请核对输出和远端状态。" + str(exc))
