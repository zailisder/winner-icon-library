"""Build a project-scoped .winner.json from local Figma SVG and raster exports and an inventory."""
import argparse
import base64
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


IMAGE_TERMS = {
    "backgrounds": "背景贴图 背景 底图 壁纸 背景图 background backdrop wallpaper bg",
    "illustrations": "插画 插图 手绘 线描 illustration drawing artwork",
    "banners": "横幅广告 横幅 广告 轮播 海报 焦点图 banner carousel billboard poster",
    "textures": "纹理装饰 纹理 装饰 材质 噪点 花纹 texture pattern grain decoration",
    "photos": "摄影图片 摄影 照片 摄影图 实拍 人像 风景 photo photography photograph portrait",
    "empty-states": "空状态 缺省图 空白页 无数据 暂无数据 无结果 empty-state no-data placeholder",
    "logos": "品牌标识 品牌商标 标识 商标 徽标 logo wordmark logotype trademark",
    "other": "其他图片 其他 其它 other miscellaneous"
}
RASTER_FORMATS = {".png":"png", ".jpg":"jpg", ".jpeg":"jpg", ".webp":"webp", ".gif":"gif", ".mp4":"mp4"}


class CategoryIndex:
    def __init__(self, catalog, images=False):
        if images:
            terms = {k:v.split() for k,v in IMAGE_TERMS.items()}
            categories = catalog.get("imageCategories", [{"id": k} for k in terms])
            categories = [c for c in categories if c["id"] in terms]
            assets = catalog.get("images", [])
        else:
            terms = json.loads(Path(__file__).with_name("category-terms.json").read_text(encoding="utf-8"))
            categories = catalog["categories"]
            assets = catalog["icons"]
        self.ids = {c["id"] for c in categories}
        self.terms = defaultdict(set)
        self.common_names = defaultdict(set)
        for category in categories:
            key = category["id"]
            for value in [key, category.get("label", ""), category.get("english", ""), *terms.get(key, [])]:
                term = normalized(value)
                if term:
                    self.terms[term].add(key)
        for icon in assets:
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
                raise ValueError("已有素材分类已不在目录中")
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


def design_link(data):
    link = urlsplit(data["link"])
    match = re.match(r"^/(?:design|file)/([a-zA-Z0-9]+)(?:/branch/([a-zA-Z0-9]+))?(?:/|$)",link.path)
    if link.scheme!="https" or link.hostname not in {"figma.com","www.figma.com"} or not match:
        raise ValueError("需要可读的 Figma 设计文件或节点链接")
    key=match.group(2) or match.group(1)
    return link, match, key


def extra_file(folder, name, fmt):
    if not isinstance(name, str):
        raise ValueError("倍率文件需要相对路径")
    relative = Path(name)
    file = folder/relative
    suffix = file.suffix.lower()
    if (relative.is_absolute() or ".." in relative.parts or not file.is_file()
            or any((folder/p).is_symlink() for p in [relative, *relative.parents])
            or not file.resolve().is_relative_to(folder.resolve())
            or (RASTER_FORMATS.get(suffix) or suffix.lstrip(".")) != fmt
            or not 0 < file.stat().st_size <= (2_000_000 if fmt == "svg" else 16_000_000)):
        raise ValueError("请提供同一批次内、格式匹配且未超限的普通文件")
    return file.read_bytes()


def add_image_sources(item, node, folder):
    fmt = item["format"]
    if "svgFile" in node:
        if fmt != "png":
            raise ValueError("配套 SVG 需要 PNG 主文件")
        item["svg"] = extra_file(folder, node["svgFile"], "svg").decode("utf-8")
    match = re.search(r"@([124])x(?:-\d+)?$", Path(node["file"]).stem, re.I)
    base = node.get("scale", int(match[1]) if match else 1)
    if type(base) is not int or base not in (1, 2, 4):
        raise ValueError("原件倍率须为整数 1、2 或 4")
    if match or "scale" in node or "scaleFiles" in node:
        item["scale"] = base
    if "scaleFiles" in node:
        files = node["scaleFiles"]
        if not isinstance(files, dict) or set(files) != {"1","2","4"}-{str(base)}:
            raise ValueError("请为原件指定另外两份倍率图片")
        item["scales"] = {key: dict(source="figma",
                            data=base64.b64encode(extra_file(folder, name, fmt)).decode("ascii"))
                          for key, name in sorted(files.items())}
    return len(item.get("svg","").encode()) + sum(len(v["data"]) for v in item.get("scales",{}).values())


def prepare(data, folder, catalog):
    link, match, key = design_link(data)
    auto_id = "figma-" + digest(key, 14)
    known = catalog.get("projects", [])
    requested_id = data.get("projectId")
    if requested_id == "common":
        project_id, title = "common", "通用"
    else:
        prior = next((p for p in known if p["id"] == (requested_id or auto_id)), None)
        if data.get("project"):
            title = project_title(data["project"])
        elif prior:
            title = prior["label"]
        else:
            slug = link.path[match.end():].strip("/").split("/")[-1]
            link_title = re.sub(r"[-_]+", " ", unquote(slug)) if slug not in match.groups() else ""
            title = project_title(data.get("fileName")) or project_title(link_title)
        if not title or title in {"全部图标", "全部图片", "通用图标", "通用图片"}:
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
    old_images = {i["name"]: i for i in catalog.get("images", [])}
    categories = CategoryIndex(catalog)
    image_categories = CategoryIndex(catalog, images=True)
    images = []
    content_bytes = 0
    unresolved = []
    seen=set()
    items=[]
    for node in data["nodes"]:
        node_id=unquote(str(node["id"])).replace("-",":")
        entry = (node_id, Path(node["file"]).suffix.lower() in RASTER_FORMATS)
        if not re.fullmatch(r"I?\d+:\d+(?:;I?\d+:\d+)*",node_id) or entry in seen:
            raise ValueError("节点编号重复或无效 "+node_id)
        seen.add(entry)
        local="fig-"+digest(key+"/"+node_id,18)
        relative = Path(node["file"])
        file = folder / relative
        suffix = file.suffix.lower()
        fmt = RASTER_FORMATS.get(suffix)
        if relative.is_absolute() or ".." in relative.parts or not (fmt or suffix == ".svg"):
            raise ValueError("请提供批次目录内的 SVG、PNG、JPG、WebP、GIF 或 MP4 相对路径")
        if fmt not in ("png","jpg","webp") and any(k in node for k in ("scale","scaleFiles","svgFile")):
            raise ValueError("仅 PNG、JPG 与 WebP 图片支持倍率")
        if project_id == "common" and not fmt:
            raise ValueError("显式通用项目只接受纯图片包")
        if (not file.is_file() or not file.resolve().is_relative_to(folder.resolve()) or
                any((folder/p).is_symlink() for p in [relative,*relative.parents])):
            raise ValueError("需要批次目录内的普通素材文件")
        byte_count = file.stat().st_size
        if not 0 < byte_count <= (16_000_000 if fmt else 8_000_000):
            raise ValueError(f"素材文件为空或超限 {relative}")
        content_bytes += 4*((byte_count+2)//3) if fmt else byte_count
        if content_bytes > 64_000_000:
            raise ValueError("请将批次分组到每包 64 MB 以内")
        label=node["label"].strip()
        stored = local if project_id == "common" else project_id+"--"+local
        prev = (old_images if fmt else old).get(stored)
        if not label:
            raise ValueError("素材缺少名称")
        tags=node.get("tags",[])
        if not isinstance(tags,list) or not all(isinstance(t,str) for t in tags):
            raise ValueError("搜索标签应为字符串数组")
        if any(re.search(r"(?:https?://|(?:^|[./])figma\.com/)", text, re.I)
               for text in (title, label, *tags)):
            raise ValueError("不能将链接写入公开的项目名、图标名或标签")
        category = (image_categories if fmt else categories).choose(node, prev, tags)
        if category is None:
            unresolved.append(f"{node_id} {label}")
            continue
        item = dict(name=local, label=label, category=category, tags=list(dict.fromkeys(["Figma"]+tags)))
        if fmt:
            item.update(format=fmt, data=base64.b64encode(file.read_bytes()).decode("ascii"))
            if fmt in ("png","jpg","webp"):
                content_bytes += add_image_sources(item, node, folder)
                if content_bytes > 64_000_000:
                    raise ValueError("请将批次分组到每包 64 MB 以内")
            if "previewOnDark" in node:
                item["previewOnDark"] = node["previewOnDark"]
            images.append(item)
        else:
            item["svg"] = file.read_text(encoding="utf-8-sig")
            items.append(item)
    if unresolved:
        raise ValueError("分类待确认：" + "、".join(unresolved) +
                         "。请 AI 查看相应图像，将 catalog.json 的 categories（图标）或 imageCategories（图片）中的合法分类 ID 填入节点 category，再重新预检。")
    if not items and not images:
        raise ValueError("未找到可导出的素材，已取消导入")
    package = {"version":1, "project":{"id":project_id, "label":title}, "icons":items}
    if images:
        package["images"] = images
    return package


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
    from image_audit import audit_images
    package=prepare(data,source.parent,catalog)
    key = design_link(data)[2]
    audit = audit_images(data, source.parent, catalog, package, repo,
                         lambda node: "fig-" + digest(key + "/" + node, 18))
    # Include all three files in the reviewed payload, even when only one export was supplied.
    density_sources = Counter()
    if package.get("images") and (repo/"tools/densities.py").is_file():
        sys.path.insert(0, str(repo/"tools"))
        from densities import ensure_scales
        total = 0
        for item in package["images"]:
            ensure_scales(item)
            total += len(item["data"])
            for variant in item.get("scales",{}).values():
                density_sources[variant["source"]] += 1
                total += len(variant["data"])
            if total > 64_000_000:
                raise ValueError("请将批次分组到每包 64 MB 以内")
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
    image_counts = Counter(item["category"] for item in package.get("images", []))
    icon_count, image_count = len(package["icons"]), len(package.get("images", []))
    print(json.dumps(dict(project=package["project"], count=icon_count+image_count,
                          iconCount=icon_count, imageCount=image_count, categoryCounts=dict(sorted(counts.items())),
                          densitySources=dict(density_sources), imageAudit=audit, imageCategoryCounts=dict(sorted(image_counts.items())), file=str(target/filename)), ensure_ascii=False))


if __name__=="__main__":
    try:
        main()
    except (ValueError, OSError, TypeError, KeyError, subprocess.CalledProcessError) as error:
        sys.exit("准备失败："+str(error))
