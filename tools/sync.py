"""Import stable icon downloads and synchronize reviewed asset paths with origin/main."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".winner-sync"
ASSET = re.compile(r"(?:icons/[\w-]+/[\w-]+\.svg|images/[a-z0-9-]+/[a-z0-9_-]+(?:\.(?:png|jpg|webp|gif|mp4|svg)|@[124]x\.(?:png|jpg|webp)))")
POLL = 3
AI_DATA = re.compile(r"ai/(?:(?:categories|projects)/[\w-]+|index|regular)\.json")
FETCH_INTERVAL = 60


def git(*args, cwd=ROOT):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_LITERAL_PATHSPECS="1")
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, env=env,
                            timeout=120)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace").strip() or "Git 操作失败")
    return os.fsdecode(result.stdout).rstrip("\n")


def script(root, name, *args):
    subprocess.run([sys.executable, str(root / "tools" / name), *args], cwd=root,
                   check=True)


@contextmanager
def lock():
    STATE.mkdir(exist_ok=True)
    with (STATE / "lock").open("a+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as err:
            raise RuntimeError("本项目已有同步进程运行") from err
        yield


def save(state):
    temp = STATE / "state.tmp"
    temp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    temp.replace(STATE / "state.json")


def changes(root):
    lines = git("status", "--porcelain=v1", "-z", "--untracked-files=all",
                "--no-renames", cwd=root)
    return [entry[3:] for entry in lines.split("\0") if entry]


def check_main():
    if git("symbolic-ref", "--short", "HEAD") != "main":
        raise RuntimeError("自动同步需要切换到 main 分支")
    for name in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge",
                 "rebase-apply", "BISECT_START", "sequencer"):
        if (ROOT / git("rev-parse", "--git-path", name)).exists():
            raise RuntimeError("请先完成进行中的 Git 操作")
    dirty = changes(ROOT)
    if dirty:
        raise RuntimeError("请先处理本地改动，再同步：" + ", ".join(dirty[:5]))


def review_remote(head, remote):
    # Only fast-forward across data files. A newly pulled build script, filter
    # configuration, symlink or submodule must never become a watcher input.
    records = git("diff", "--raw", "--no-renames", "-z", head, remote).split("\0")
    for meta, path in zip(records[::2], records[1::2]):
        fields = meta.split()
        if (path not in {"catalog.json", "index.html"} and not ASSET.fullmatch(path)
                and not AI_DATA.fullmatch(path)) or fields[1] not in {
                "100644", "000000"}:
            raise RuntimeError("远端含需手动审查的改动：" + path)


def push(head):
    git("-c", "push.followTags=false", "push", "--no-recurse-submodules", "origin",
        head + ":refs/heads/main")


def synchronize(state):
    check_main()
    head = git("rev-parse", "HEAD")
    git("fetch", "--no-tags", "--no-recurse-submodules", "origin", "refs/heads/main")
    remote = git("rev-parse", "FETCH_HEAD")
    if head != remote:
        base = git("merge-base", head, remote)
        if base == head:
            review_remote(head, remote)
            check_main()
            state["build"] = True
            save(state)
            git("merge", "--ff-only", remote)
        elif base == remote and state.get("pending") == head and git(
                "rev-parse", head + "^") == remote:
            rebuild(state)
            push(head)
        else:
            raise RuntimeError("本地含未发布的个人提交或分支已分叉，请手动处理")
    if state.get("pending"):
        state.pop("pending")
        save(state)
    rebuild(state)


def rebuild(state, *, local=False):
    if state.get("build") or not (ROOT / "dist/index.html").is_file():
        if local and state.get("build") and (ROOT / "tools/standalone.py").is_file():
            script(ROOT, "build.py", "--standalone")
        else:
            script(ROOT, "build.py")
        state["build"] = False
        save(state)


def scan(inbox):
    files = {}
    project = inbox == ROOT / "inbox"
    entries = []
    for path in inbox.iterdir():
        if path.name.startswith(".") or path.is_symlink():
            continue
        if path.name.endswith(".winner.json") or project and path.suffix.lower() == ".svg":
            entries.append(path)
        elif project and path.is_dir() and re.fullmatch(r"[a-z0-9-]+", path.name):
            entries.extend(child for child in path.iterdir()
                           if child.suffix.lower() == ".svg" and
                           not child.name.startswith(".") and not child.is_symlink())
    for entry in entries:
        try:
            info = entry.stat()
        except FileNotFoundError:
            continue
        if stat.S_ISREG(info.st_mode):
            files[entry] = (info.st_ino, info.st_size, info.st_mtime_ns)
    return files


def snapshot(inbox, staging, state):
    first = scan(inbox)
    if not first:
        return {}
    time.sleep(1)
    second = scan(inbox)
    if first != second:
        raise RuntimeError("收件目录仍在写入，请稍后重试")
    new = {}
    nested = {source.parent.name for source in first if source.parent != inbox}
    if nested:
        catalog = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))
        unknown = nested - {entry["id"] for entry in catalog["categories"]}
        if unknown:
            raise ValueError("收件目录中出现未知分类：" + ", ".join(sorted(unknown)))
    for source in sorted(first, key=lambda p: (first[p][2], str(p))):
        if first[source][1] > 64_000_000:
            raise ValueError("输入超过 64 MB：" + str(source))
        dest = staging / source.relative_to(inbox)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
        digest = hashlib.sha256(dest.read_bytes()).hexdigest()
        if state["files"].get(str(source)) != digest:
            new[source] = (dest, digest)
    if first != scan(inbox):
        raise RuntimeError("文件在读取时发生变化，请稍后重试")
    return new


def commit_batch(new, *, preview=None, push_base=None):
    """Stage a complete batch in isolation. Team previews leave main untouched."""
    head = git("rev-parse", "HEAD")
    if push_base is not None and head != push_base:
        raise RuntimeError("导出基线已变更，请核对冲突")
    STATE.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=STATE) as tmp:
        tree = Path(tmp) / "tree"
        git("worktree", "add", "--detach", str(tree), head)
        try:
            for dest, _ in new.values():
                script(tree, "ingest.py", str(dest))
            paths = changes(tree)
            if not paths:
                if preview is not None:
                    shutil.copyfile(tree / "index.html", preview)
                return None
            for path in paths:
                file = tree / path
                if (path != "catalog.json" and not ASSET.fullmatch(path)) or file.is_symlink():
                    raise RuntimeError("导入器产生了意外路径：" + path)
            if (tree / "tools/standalone.py").is_file():
                script(tree, "build.py", "--standalone")
                paths.append("index.html")
                paths.extend(path for path in changes(tree) if AI_DATA.fullmatch(path))
            else:
                script(tree, "build.py")
            if preview is not None:
                shutil.copyfile(tree / "index.html", preview)
                if push_base is None:
                    return None
            # Pass NUL-separated paths on stdin so large exports fit OS limits.
            filelist = Path(tmp) / "paths"
            filelist.write_bytes(b"".join(os.fsencode(p) + b"\0" for p in paths))
            git("add", "--pathspec-from-file=" + str(filelist), "--pathspec-file-nul", cwd=tree)
            git("commit", "-m", "更新 Winner 图标库", cwd=tree)
            imported = git("rev-parse", "HEAD", cwd=tree)
            check_main()
            if git("rev-parse", "HEAD") != head:
                raise RuntimeError("导入期间分支已更新，请重试")
            if push_base is not None:
                # A read-only contributor still gets a preview and a package.
                # Only advance their checkout after the remote accepts the batch.
                push(imported)
                check_main()
                if git("rev-parse", "HEAD") not in {head, imported}:
                    raise RuntimeError("已推送，工作区同时发生变化，请核对远端 " + imported)
            git("merge", "--ff-only", imported)
            return imported
        finally:
            git("worktree", "remove", "--force", str(tree))


def cycle(inbox, local, state):
    if not local:
        synchronize(state)
    with TemporaryDirectory(dir=STATE) as tmp:
        new = snapshot(inbox, Path(tmp), state)
        if new:
            if local:
                for source, (dest, digest) in new.items():
                    script(ROOT, "ingest.py", str(dest))
                    state["files"][str(source)] = digest
                    state["build"] = True
                    save(state)
            else:
                commit = commit_batch(new)
                if commit:
                    state.update(pending=commit, build=True)
                state["files"].update({str(src): pair[1] for src, pair in new.items()})
                save(state)
    rebuild(state, local=local)
    if not local and state.get("pending"):
        push(state["pending"])
        state.pop("pending")
        save(state)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inbox", type=Path, default=ROOT / "inbox")
    parser.add_argument("--watch", action="store_true")
    parser.add_argument("--local", action="store_true")
    parser.add_argument("--publish", action="store_true", help="推送完成后发布到授权的私有站点")
    args = parser.parse_args()
    if args.publish and args.local:
        parser.error("--publish 需要已同步的 GitHub 主分支")
    if args.publish:
        from publish import publish, getpass
        token = getpass.getpass("Sites 服务授权（隐藏输入） ")
        if not token:
            parser.error("站点授权为空")
    inbox = args.inbox.resolve()
    if inbox == ROOT / "inbox":
        inbox.mkdir(exist_ok=True)
    elif not inbox.is_dir() or any(p.startswith(".") for p in inbox.parts):
        raise ValueError("收件目录必须是已有的非隐藏目录")
    with lock():
        file = STATE / "state.json"
        state = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {"files": {}}
        previous = None
        last = 0
        while True:
            try:
                current = scan(inbox)
                if current != previous or time.monotonic() - last >= FETCH_INTERVAL:
                    previous = current
                    last = time.monotonic()
                    cycle(inbox, args.local, state)
                    if args.publish:
                        head = git('rev-parse', 'HEAD')
                        if state.get('published') != head:
                            # Rebuild from the synced checkout even if dist/ was edited locally.
                            check_main()
                            script(ROOT, 'build.py')
                            check_main()
                            if head != git('rev-parse', 'HEAD'):
                                raise RuntimeError('构建期间分支已更新，请重试')
                            state['site_version'] = publish(token)
                            state['published'] = head
                            save(state)
                    print("图标同步完成", flush=True)
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as err:
                if not args.watch:
                    raise
                print(str(err), file=sys.stderr, flush=True)
            if not args.watch:
                return
            time.sleep(POLL)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
