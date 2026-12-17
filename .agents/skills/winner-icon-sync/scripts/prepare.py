"""Build a project-scoped .winner.json from local Figma SVG exports and an inventory."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit, unquote
from unicodedata import normalize


def digest(value, width):
    return hashlib.sha256(value.encode()).hexdigest()[:width]


def normalized(value):
    value = normalize("NFKC", value)
    value = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", value)
    return " ".join(re.findall(r"[a-z0-9]+|[\u3400-\u9fff]+", value.casefold()))


class CategoryIndex:
    def __init__(self, catalog):
        terms = json.loads(Path(__file__).with_name("category-terms.json").read_text(encoding="utf-8"))
        self.ids = {c["id"] for c in catalog["categories"]}
        self.terms = defaultdict(set)
        self.common_names = defaultdict(set)
        for category in catalog["categories"]:
            key = category["id"]
            for value in [key, category.get("label", ""), category.get("english", ""), *terms.get(key, [])]:
                term = normalized(value)
                if term:
                    self.terms[term].add(key)
        for icon in catalog["icons"]:
            if icon.get("project", "common") != "common" or icon["category"] not in self.ids:
                continue
            for field in ("name", "label"):
                value = normalized(icon.get(field, ""))
                if value:
                    self.common_names[value].add(icon["category"])

    def semantics(self, values):
        matches = set()
        for value in values:
            text = normalized(value)
            if text in self.terms:
                matches.update(self.terms[text])
                continue
            for term, keys in self.terms.items():
                if re.search(r"[\u3400-\u9fff]", term):
                    found = term in text
                else:
                    found = " " + term + " " in " " + text + " "
                if found:
                    matches.update(keys)
        return matches

    def choose(self, node, previous, tags):
        if previous:
            if previous["category"] not in self.ids:
                raise ValueError("已有图标分类已不在目录中")
            return previous["category"]
        if "category" in node:
            if not isinstance(node["category"], str) or node["category"] not in self.ids:
                raise ValueError(f"节点 {node['id']} 的显式分类无效 {node['category']}")
            return node["category"]
        groups = node.get("group", [])
        if isinstance(groups, str):
            groups = re.split(r"[/＞>›]", groups)
        if not isinstance(groups, list) or not all(isinstance(g, str) for g in groups):
            raise ValueError("group 应为分组路径或从外到内的字符串数组")
        for group in reversed(groups):
            candidates = self.semantics([group])
            if len(candidates) == 1:
                return next(iter(candidates))
        names = [node["label"]]
        if node.get("name"):
            if not isinstance(node["name"], str):
                raise ValueError("name 应为图层的原始名称")
            names.append(node["name"])
        common = set().union(*(self.common_names.get(normalized(name), set()) for name in names))
        candidates = set()
        for evidence in (common, self.semantics(names), self.semantics(tags)):
            if evidence:
                if candidates:
                    candidates &= evidence
                    if not candidates:
                        return None
                else:
                    candidates = evidence.copy()
                if len(candidates) == 1:
                    return next(iter(candidates))
        return None


def project_title(value):
    if not isinstance(value, str):
        return ""
    title = normalize("NFC", value.strip())
    if not title or len(title) > 100 or not title.isprintable():
        return ""
    plain = normalize("NFKC", title).strip().casefold()
    if not any(ch.isalpha() for ch in plain) or re.fullmatch(
        r"(?:frame|group|page|layer|component|untitled(?: design)?|icons?(?: library)?|"
        r"未命名(?:文件|设计)?|画框|分组|图层|页面|图标(?:库|集)?|通用)(?:[\s_-]*\d+)?", plain
    ):
        return ""
    return title


def prepare(data, folder, catalog):
    link = urlsplit(data["link"])
    match = re.match(r"^/(?:design|file)/([a-zA-Z0-9]+)(?:/branch/([a-zA-Z0-9]+))?(?:/|$)",link.path)
    if link.scheme!="https" or link.hostname not in {"figma.com","www.figma.com"} or not match:
        raise ValueError("需要可读的 Figma 设计文件或节点链接")
    key=match.group(2) or match.group(1)
    auto_id = "figma-" + digest(key, 14)
    known = catalog.get("projects", [])
    requested_id = data.get("projectId")
    prior = next((p for p in known if p["id"] == (requested_id or auto_id)), None)
    if data.get("project"):
        title = project_title(data["project"])
    elif prior:
        title = prior["label"]
    else:
        slug = link.path[match.end():].strip("/").split("/")[-1]
        link_title = re.sub(r"[-_]+", " ", unquote(slug)) if slug not in match.groups() else ""
        title = project_title(data.get("fileName")) or project_title(link_title)
    if not title or title == "全部图标":
        raise ValueError("项目名称无法判定，请 AI 根据 Figma 文件或系统上下文补充 inventory.project 后重新预检")
    existing = next((p for p in known if normalize("NFC", p["label"]).casefold() == title.casefold()), None)
    project_id = requested_id or (existing or {}).get("id") or auto_id
    if not isinstance(project_id, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*",project_id) or len(project_id)>40 or project_id=="common":
        raise ValueError("项目标识无效")
    if existing and existing["id"] != project_id:
        raise ValueError("请复用已存在的同名项目标识")
    if existing and not data.get("rename"):
        title = existing["label"]
    if prior and prior["id"] == project_id and prior["label"] != title and not data.get("rename"):
        raise ValueError("该文件已关联其他菜单，请沿用已有项目名称或为不同项目指定独立 projectId")
    old={i["name"]:i for i in catalog["icons"]}
    categories = CategoryIndex(catalog)
    unresolved = []
    seen=set()
    items=[]
    for node in data["nodes"]:
        node_id=unquote(str(node["id"])).replace("-",":")
        if not re.fullmatch(r"I?\d+:\d+(?:;I?\d+:\d+)*",node_id) or node_id in seen:
            raise ValueError("节点编号重复或无效 "+node_id)
        seen.add(node_id)
        local="fig-"+digest(key+"/"+node_id,18)
        file=folder/node["file"]
        if (file.is_symlink() or file.suffix.lower()!=".svg" or not file.is_file() or
                not file.resolve().is_relative_to(folder.resolve()) or file.stat().st_size>8_000_000):
            raise ValueError("需使用本批次目录内的有效 SVG 文件")
        label=node["label"].strip()
        prev=old.get(project_id+"--"+local)
        if not label:
            raise ValueError("图标缺少名称")
        tags=node.get("tags",[])
        if not isinstance(tags,list) or not all(isinstance(t,str) for t in tags):
            raise ValueError("搜索标签应为字符串数组")
        if any(re.search(r"(?:https?://|(?:^|[./])figma\.com/)", text, re.I)
               for text in (title, label, *tags)):
            raise ValueError("不能将链接写入公开的项目名、图标名或标签")
        category = categories.choose(node, prev, tags)
        if category is None:
            unresolved.append(f"{node_id} {label}")
            continue
        items.append(dict(name=local,label=label,category=category,tags=list(dict.fromkeys(["Figma"]+tags)),
                          svg=file.read_text(encoding="utf-8-sig")))
    if unresolved:
        raise ValueError("分类待确认：" + "、".join(unresolved) +
                         "。请 AI 查看相应图标图像，将 catalog.json 中的合法分类 ID 填入节点 category，再重新预检。")
    if not items:
        raise ValueError("未找到可导出的图标，已取消导入")
    return {"version":1,"project":{"id":project_id,"label":title},"icons":items}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory",type=Path)
    parser.add_argument("--repo",type=Path,default=Path.cwd())
    parser.add_argument("--out",type=Path,required=True,help="目录，默认只生成并校验，未通过校验时不落盘")
    opts=parser.parse_args()
    repo=opts.repo.resolve()
    source=opts.inventory.resolve()
    data=json.loads(source.read_text(encoding="utf-8"))
    catalog=json.loads((repo/"catalog.json").read_text(encoding="utf-8"))
    package=prepare(data,source.parent,catalog)
    payload=(json.dumps(package,ensure_ascii=False,separators=(",",":"))+"\n").encode()
    if len(payload)>64_000_000:
        raise ValueError("请将批次分组到每包 64 MB 以内")
    target=opts.out.resolve()
    target.mkdir(parents=True,exist_ok=True)
    filename=package["project"]["id"]+"-"+hashlib.sha256(payload).hexdigest()[:16]+".winner.json"
    with tempfile.TemporaryDirectory(dir=target,prefix=".winner-check-") as tmp:
        path=Path(tmp)/filename
        path.write_bytes(payload)
        subprocess.run([sys.executable,str(repo/"tools/ingest.py"),str(path),"--dry-run"],cwd=repo,check=True)
        os.replace(path,target/filename)
    counts = Counter(icon["category"] for icon in package["icons"])
    print(json.dumps(dict(project=package["project"], count=len(package["icons"]),
                          categoryCounts=dict(sorted(counts.items())), file=str(target/filename)), ensure_ascii=False))

if __name__=="__main__":
    try:
        main()
    except (ValueError, OSError, TypeError, KeyError, subprocess.CalledProcessError) as error:
        sys.exit("准备失败："+str(error))
