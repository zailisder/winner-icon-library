"""校验并导入 SVG 文件、Figma 导出包或收件箱目录。"""
import argparse
import base64
import binascii
from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys
import tempfile
import unicodedata
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
NS = "{http://www.w3.org/2000/svg}"
XLINK = "{http://www.w3.org/1999/xlink}href"
ELEMENTS = set("""svg g path rect circle ellipse polygon polyline line defs clipPath mask
linearGradient radialGradient stop pattern symbol use title desc filter feBlend
feColorMatrix feComposite feFlood feGaussianBlur feOffset feDropShadow""".split())
ATTRIBUTES = set("""id d x y x1 y1 x2 y2 cx cy r rx ry fx fy fr width height viewBox
version preserveAspectRatio points transform gradientTransform gradientUnits spreadMethod
offset clipPathUnits maskUnits maskContentUnits patternUnits patternContentUnits
patternTransform filterUnits primitiveUnits in in2 result type values mode operator
stdDeviation dx dy k1 k2 k3 k4 pathLength role aria-hidden aria-label focusable""".split())
PRESENTATION = set("""fill fill-rule fill-opacity stroke stroke-width stroke-linecap
stroke-linejoin stroke-opacity stroke-miterlimit stroke-dasharray stroke-dashoffset
opacity clip-rule clip-path mask mask-type filter stop-color stop-opacity flood-color
flood-opacity color color-interpolation-filters vector-effect shape-rendering
display visibility mix-blend-mode isolation overflow""".split())
LOCAL_ID = r"[A-Za-z_][A-Za-z0-9_.:-]*"
SIMPLE = re.compile(r"[A-Za-z0-9_.%#,+\s-]+")
WINDOWS_RESERVED = {"con", "prn", "aux", "nul"} | {
    f"{prefix}{i}" for prefix in ("com", "lpt") for i in range(1, 10)
}
TRANSFORM = re.compile(r"(?:(?:matrix|translate|scale|rotate|skewX|skewY)\([0-9eE+.,\s-]+\)[,\s]*)+")


def check_paint(key, value):
    if key not in PRESENTATION or not (
        SIMPLE.fullmatch(value)
        or re.fullmatch(r"url\(#" + LOCAL_ID + r"\)", value)
        or re.fullmatch(r"(?:rgba?|hsla?)\([0-9+.,%/\s-]+\)", value)
        or re.fullmatch(r"color\(display-p3 [0-9+.%/\s-]+\)", value)
    ):
        raise ValueError(f"不支持的 SVG 样式 {key}")


def validate_svg(raw):
    if not isinstance(raw, str) or len(raw) > 2_000_000:
        raise ValueError("SVG 缺失或超过大小上限")
    raw = re.sub(r"^\s*<\?xml\s+[^?<>]*\?>", "", raw).strip()
    raw = re.sub(r"<!--[^<>]*?-->", "", raw).strip()
    if "<!" in raw or "<?" in raw:
        raise ValueError("SVG 含不支持的 XML 声明或注释")
    try:
        svg = ET.fromstring(raw)
    except ET.ParseError as err:
        raise ValueError(f"SVG 解析失败 {err}") from err
    if svg.tag != NS + "svg":
        raise ValueError("SVG 需要声明标准命名空间")
    mode = "fill"
    for node in svg.iter():
        if not node.tag.startswith(NS) or node.tag[len(NS):] not in ELEMENTS:
            raise ValueError(f"不支持的 SVG 元素 {node.tag}")
        for key, value in node.attrib.items():
            if key in ("href", XLINK):
                if not re.fullmatch("#" + LOCAL_ID, value):
                    raise ValueError("SVG 只能引用内部元素")
            elif key == "style":
                for decl in value.split(";"):
                    if decl.strip():
                        prop, _, val = decl.partition(":")
                        check_paint(prop.strip(), val.strip())
            elif key in PRESENTATION:
                check_paint(key, value)
            elif key in {"transform", "patternTransform", "gradientTransform"}:
                if not TRANSFORM.fullmatch(value):
                    raise ValueError(f"SVG 变换无效 {key}")
            elif key not in ATTRIBUTES or not SIMPLE.fullmatch(value):
                raise ValueError(f"不支持的 SVG 属性 {key}")
            if key == "stroke" and value != "none":
                mode = "stroke"
    box = svg.get("viewBox")
    if box is None:
        dims = [svg.get(k, "").removesuffix("px") for k in ("width", "height")]
        box = "0 0 " + " ".join(dims)
    numbers = [float(x) for x in re.split(r"[\s,]+", box.strip())]
    if len(numbers) != 4 or not all(map(math.isfinite, numbers)) or min(numbers[2:]) <= 0:
        raise ValueError("SVG 需要有效的 viewBox 或宽高")
    return raw + "\n", box, mode


SVG_IMAGE_FIELDS = ("svgPath", "svgBytes", "svgWidth", "svgHeight")


def image_svg_data(raw, relative):
    _, box, _ = validate_svg(raw)
    # The downloadable file is the exact UTF-8 source, including the XML
    # declaration and comments that the icon normalizer removes.
    data = raw.encode("utf-8")
    header = re.match(r'^\s*<\?xml\s+([^?<>]+)\?>', raw)
    if header:
        encoding = re.search(r"""\bencoding\s*=\s*(['"])(.*?)\1""", header[1])
        if encoding and encoding[2].lower() not in ("utf-8", "utf8"):
            raise ValueError("配套 SVG 原文须为 UTF-8")
    try:
        ET.fromstring(data)
    except (ET.ParseError, LookupError) as err:
        raise ValueError("配套 SVG 原文不是有效 XML") from err
    width, height = map(float, re.split(r"[\s,]+", box.strip())[2:])
    meta = dict(svgPath=relative.as_posix(), svgBytes=len(data),
                svgWidth=int(width) if width.is_integer() else width,
                svgHeight=int(height) if height.is_integer() else height)
    return data, meta


def checked_image_svg(root, relative, row):
    path = root / relative
    if any(p.is_symlink() for p in (path, path.parent, path.parent.parent)):
        raise ValueError("配套 SVG 路径含符号链接")
    if (row.get("svgPath") != relative.as_posix() or not path.is_file()
            or type(row.get("svgBytes")) is not int or row["svgBytes"] != path.stat().st_size
            or row["svgBytes"] > 8_000_000):
        raise ValueError("配套 SVG 路径或大小不符")
    raw, expected = image_svg_data(path.read_bytes().decode("utf-8"), relative)
    if (any(type(row.get(key)) not in (int,float) for key in ("svgWidth","svgHeight"))
            or any(row.get(key) != value for key,value in expected.items())):
        raise ValueError("配套 SVG 元数据不符")
    return raw


def update_image_svg(root, relative, item, existing, changed_primary, meta, changes):
    vector = relative.with_suffix(".svg")
    path = root/vector
    paired = bool(existing and any(key in existing for key in SVG_IMAGE_FIELDS))
    if not paired and "svg" not in item:
        return False
    if meta["format"] != "png":
        raise ValueError("配套 SVG 需要 PNG 主文件")
    if path.is_symlink() or (not paired and path.exists()):
        raise ValueError(f"配套 SVG 目标为符号链接或已有未登记文件 {vector}")
    current = checked_image_svg(root, vector, existing) if paired else None
    if "svg" not in item:
        if changed_primary:
            raise ValueError("更换已配对的 PNG 时请同时提供 SVG")
        meta.update({key:existing[key] for key in SVG_IMAGE_FIELDS})
        return False
    data, fields = image_svg_data(item["svg"], vector)
    meta.update(fields)
    if current != data:
        changes[path] = data
        return True
    return False


def checked_file(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"需要普通文件 {path}")


def project_metadata(value):
    if not isinstance(value, dict):
        raise ValueError("项目需要 id 和 label")
    key, label = value.get("id"), value.get("label")
    if (not isinstance(key, str) or len(key) > 40 or key == "common"
            or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", key)):
        raise ValueError(f"项目标识无效 {key}")
    if not isinstance(label, str) or not label.strip() or label.strip() in {"通用", "通用图标", "通用图片", "全部图标", "全部图片"}:
        raise ValueError("项目名称不能为空或与通用菜单、全部素材菜单重名")
    return {"id": key, "label": unicodedata.normalize("NFC", label.strip())}


def merge_project(catalog, project, batch_labels):
    key, label = project["id"], project["label"]
    if batch_labels.setdefault(key, label) != label:
        raise ValueError(f"同一批次含有冲突的项目名称 {key}")
    projects = catalog.setdefault("projects", [])
    previous = None
    for entry in projects:
        if entry["id"] == key:
            previous = entry
        elif unicodedata.normalize("NFC", entry["label"].strip()).casefold() == label.casefold():
            raise ValueError(f"项目名称已由其他项目使用 {label}")
    if previous is None:
        projects.append(project)
        return True
    changed = previous["label"] != label
    previous["label"] = label
    return changed


def read_items(path, category):
    checked_file(path)
    if path.stat().st_size > 64_000_000:
        raise ValueError(f"输入超过 64 MB {path}")
    raw = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".svg":
        return None, [dict(name=path.stem, category=category, svg=raw)], []
    if not path.name.endswith(".winner.json"):
        raise ValueError(f"未知输入格式 {path}")
    package = json.loads(raw)
    if not isinstance(package, dict) or package.get("version") != 1 or not ("icons" in package or "images" in package):
        raise ValueError(f"无效的 Winner v1 素材包 {path}")
    icons, images = package.get("icons", []), package.get("images", [])
    if not isinstance(icons, list) or not isinstance(images, list):
        raise ValueError("icons 和 images 必须为数组")
    if package.get("project") == {"id": "common", "label": "通用"}:
        if icons or not images:
            raise ValueError("显式通用项目只接受纯图片包")
        project = None
    else:
        project = project_metadata(package["project"]) if "project" in package else None
    if not project and images and icons:
        raise ValueError("通用图片需要单独的图片包")
    return project, icons, images


def inputs(source, categories):
    if source.is_symlink():
        raise ValueError(f"不接受符号链接 {source}")
    if not source.is_dir():
        yield source, source.parent.name if source.parent.name in categories else "general"
        return
    for path in sorted(source.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"不接受符号链接 {path}")
        if path.is_dir() or not (path.suffix.lower() == ".svg" or path.name.endswith(".winner.json")):
            continue
        rel = path.relative_to(source)
        if len(rel.parts) == 1:
            yield path, "general"
        elif len(rel.parts) == 2 and rel.parts[0] in categories and path.suffix.lower() == ".svg":
            yield path, rel.parts[0]
        else:
            raise ValueError(f"无效的收件箱路径 {rel}")


@contextmanager
def import_lock(root):
    key = hashlib.sha256(os.fsencode(root)).hexdigest()
    with (Path(tempfile.gettempdir()) / ("winner-icons-" + key + ".lock")).open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def save_batch(root, changes):
    with tempfile.TemporaryDirectory(dir=root) as temp:
        staged = Path(temp)
        for i, content in enumerate(changes.values()):
            if content is not None:
                (staged / str(i)).write_bytes(content)
        done = []
        try:
            for i, path in enumerate(changes):
                path.parent.mkdir(parents=True, exist_ok=True)
                backup = staged / f"{i}.old" if path.exists() else None
                if backup:
                    backup.write_bytes(path.read_bytes())
                if changes[path] is None:
                    path.unlink()
                else:
                    (staged / str(i)).replace(path)
                done.append((path, backup))
        except BaseException:
            for path, backup in reversed(done):
                if backup:
                    backup.replace(path)
                else:
                    path.unlink()
            raise


STATIC_FORMATS = ("png","jpg","webp")
DENSITIES = (1,2,4)
DENSITY_SOURCES = ("figma","svg","downsampled","upscaled")


def density_path(primary, scale):
    return primary.with_name(f"{primary.stem}@{scale}x{primary.suffix}")


def density_records(meta, primary):
    """Check the complete catalog mapping before using a path for reading or cleanup."""
    if "scale" not in meta and "scales" not in meta:
        return {}
    base, records = meta.get("scale"), meta.get("scales")
    if (meta.get("format") not in STATIC_FORMATS or type(base) is not int or base not in DENSITIES
            or any(type(meta.get(k)) is not int or meta[k] <= 0 for k in ("width","height","bytes"))
            or not isinstance(records,dict) or set(records) != {"1","2","4"}):
        raise ValueError("静态图片倍率清单不完整")
    for scale in DENSITIES:
        row = records[str(scale)]
        original = scale == base
        path = primary if original else density_path(primary,scale)
        if (not isinstance(row,dict) or row.get("path") != path.as_posix()
                or any(type(row.get(k)) is not int or row[k] <= 0 for k in ("width","height","bytes"))
                or row.get("source") not in (("original",) if original else DENSITY_SOURCES)):
            raise ValueError(f"图片倍率文件元数据无效 {path}")
        if original and any(row[k] != meta[k] for k in ("width","height","bytes")):
            raise ValueError("原件倍率元数据不一致")
        if any(abs(meta[k]*scale-row[k]*base) >= max(scale,base) for k in ("width","height")):
            raise ValueError(f"倍率图片尺寸不符 {path}")
    return records


def decode_image(encoded, fmt):
    if __package__:
        from .images import MAX_IMAGE_BYTES, image_dimensions
    else:
        from images import MAX_IMAGE_BYTES, image_dimensions
    if not isinstance(encoded,str) or len(encoded) > 4*((MAX_IMAGE_BYTES+2)//3):
        raise ValueError("图片缺失或超过 16 MB")
    raw = base64.b64decode(encoded, validate=True)
    width,height = image_dimensions(raw,fmt)
    return raw,width,height


def update_densities(root, primary, item, existing, meta, changed_art, changes):
    old = {}
    if existing:
        old_primary = primary.with_suffix("."+existing["format"])
        for key,row in density_records(existing,old_primary).items():
            if int(key) != existing["scale"]:
                path = root/row["path"]
                if path.is_symlink():
                    raise ValueError(f"倍率文件包含符号链接 {path}")
                old[path] = row
    explicit = "scale" in item or "scales" in item
    static = item["format"] in STATIC_FORMATS
    if not static and explicit:
        raise ValueError("仅静态图片支持倍率")
    if "scale" in item and (type(item["scale"]) is not int or item["scale"] not in DENSITIES):
        raise ValueError("原件倍率须为整数 1、2 或 4")
    if static and "scales" not in item:
        if old and not changed_art and not explicit:
            # A repeated legacy export does not replace a designer's exact variants.
            for path,row in old.items():
                if not path.is_file() or path.stat().st_size != row["bytes"]:
                    raise ValueError(f"已有倍率文件缺失或损坏 {path}")
            meta.update(scale=existing["scale"],scales=existing["scales"])
            return False
        if Path(__file__).with_name("densities.py").is_file():
            if __package__:
                from .densities import ensure_scales
            else:
                from densities import ensure_scales
            if meta.get("svgPath") and "svg" not in item:
                raw = checked_image_svg(root,primary.with_suffix(".svg"),meta)
                item = {**item,"svg":raw.decode("utf-8")}
            ensure_scales(item)
            explicit = True
        elif old or explicit:
            raise ValueError("请提供倍率文件或安装完整倍率生成工具")
    changed = False
    if static and explicit:
        base, variants = item.get("scale",1), item.get("scales")
        if (type(base) is not int or base not in DENSITIES or not isinstance(variants,dict)
                or set(variants) != {str(n) for n in DENSITIES if n != base}):
            raise ValueError("需指定 1、2 或 4 倍原件并提供另外两份倍率图片")
        records = {str(base):{**{k:meta[k] for k in ("path","width","height","bytes")}, "source":"original"}}
        for key,variant in variants.items():
            if (not isinstance(variant,dict) or variant.get("source") not in DENSITY_SOURCES):
                raise ValueError(f"图片倍率来源无效 {key}")
            raw,w,h = decode_image(variant.get("data"),item["format"])
            relative = density_path(primary,int(key))
            path = root/relative
            if path.is_symlink() or (path.exists() and path not in old):
                raise ValueError(f"倍率目标含符号链接或未登记的同名文件 {relative}")
            old.pop(path,None)
            records[key] = dict(path=relative.as_posix(),width=w,height=h,bytes=len(raw),source=variant["source"])
            if not path.is_file() or path.stat().st_size != len(raw) or path.read_bytes() != raw:
                changes[path] = raw
                changed = True
        meta.update(scale=base,scales=records)
        density_records(meta,primary)
    for obsolete in old:
        if obsolete.exists():
            changes[obsolete] = None
        changed = True
    return changed


def image_changes(root, catalog, images, project_id, project_changed, indexed, seen, changes):
    # Standalone SVG-only installations do not need the image parser.
    if __package__:
        from .images import IMAGE_CATEGORIES
    else:
        from images import IMAGE_CATEGORIES

    categories = {c["id"] for c in IMAGE_CATEGORIES} & {
        c["id"] for c in catalog.setdefault("imageCategories", IMAGE_CATEGORIES)}
    count = 0
    for item in images:
        if not isinstance(item, dict):
            raise ValueError("无效的图片记录")
        local, cat, fmt = item.get("name"), item.get("category"), item.get("format")
        if not isinstance(local, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,119}", local):
            raise ValueError("图片名须为小写英文字母、数字、下划线或连字符")
        name = local if project_id == "common" else f"{project_id}--{local}"
        if (project_id == "common" and "--" in name) or name in WINDOWS_RESERVED:
            raise ValueError(f"保留图片名 {name}")
        if not isinstance(cat, str) or cat not in categories or fmt not in ("png", "jpg", "webp", "gif", "mp4"):
            raise ValueError(f"图片分类或格式无效 {name}")
        existing = indexed.get(name)
        if name in seen or (existing and (existing["name"] != name or existing["category"] != cat
                                      or existing.get("project", "common") != project_id)):
            raise ValueError(f"图片名与已有记录冲突 {name}")
        seen.add(name)
        label, tags = item.get("label",local), item.get("tags",[])
        if not isinstance(label, str) or not label.strip() or not isinstance(tags, list) or not all(isinstance(t,str) for t in tags):
            raise ValueError(f"图片名称或标签无效 {name}")
        try:
            data,w,h = decode_image(item.get("data"),fmt)
        except (ValueError,binascii.Error) as error:
            raise ValueError(f"{name} · 图片数据无效 {error}") from error
        relative = Path("images",cat,name+"."+fmt)
        dest = root/relative
        if any(p.is_symlink() for p in (dest,dest.parent,dest.parent.parent)):
            raise ValueError(f"图片目标路径含符号链接 {dest}")
        previous_path = None
        if existing:
            old_format = existing.get("format")
            if old_format not in ("png","jpg","webp","gif","mp4"):
                raise ValueError(f"现有图片格式无效 {name}")
            old_relative = relative.with_suffix("."+old_format)
            if existing.get("path") != old_relative.as_posix():
                raise ValueError(f"现有图片路径不一致 {name}")
            previous_path = root/old_relative
            if previous_path.is_symlink():
                raise ValueError(f"原图片包含符号链接 {name}")
        if dest.exists() and dest != previous_path:
            raise ValueError(f"图片目标已存在且未登记 {dest}")
        meta = dict(name=name,label=label.strip(),category=cat,tags=tags,format=fmt,width=w,height=h,
                    bytes=len(data),path=relative.as_posix())
        if "previewOnDark" in item:
            if type(item["previewOnDark"]) is not bool:
                raise ValueError("previewOnDark 必须是布尔值")
            meta["previewOnDark"] = item["previewOnDark"]
        if project_id != "common":
            meta["project"] = project_id
        different = not dest.exists() or dest.stat().st_size != len(data) or dest.read_bytes() != data
        if different:
            changes[dest] = data
        vector_changed = update_image_svg(root, relative, item, existing, different, meta, changes)
        density_changed = update_densities(root, relative, item, existing, meta,
                                           different or vector_changed, changes)
        if previous_path and previous_path != dest and previous_path.exists():
            changes[previous_path] = None
        if not existing:
            catalog.setdefault("images",[]).append(meta)
        if project_changed or different or vector_changed or density_changed or not existing or any(existing.get(k) != v for k,v in meta.items()):
            count += 1
        if existing:
            if "scales" not in meta:
                existing.pop("scales",None)
                existing.pop("scale",None)
            existing.update(meta)
    return count


def ingest(source: Path, root: Path, dry_run=False):
    root = root.resolve()
    with import_lock(root):
        catalog_path = root / "catalog.json"
        checked_file(catalog_path)
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
        categories = {c["id"] for c in catalog["categories"]}
        entries = {v["name"].casefold(): v for v in catalog["icons"]}
        if len(entries) != len(catalog["icons"]):
            raise ValueError("现有目录含重名图标")
        changes = {}
        seen = set()
        indexed_images = {v["name"].casefold(): v for v in catalog.get("images", [])}
        if len(indexed_images) != len(catalog.get("images", [])):
            raise ValueError("现有目录含重名图片")
        seen_images = set()
        batch_labels = {}
        count = 0
        for path, category in inputs(source, categories):
            project, items, images = read_items(path, category)
            project_id = project["id"] if project else "common"
            project_changed = bool(project and (items or images) and merge_project(catalog, project, batch_labels))
            if images:
                count += image_changes(root, catalog, images, project_id, project_changed, indexed_images, seen_images, changes)
            for item in items:
                if not isinstance(item, dict):
                    raise ValueError(f"无效的图标记录 {path}")
                name = item.get("name")
                cat = item.get("category", "general")
                if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,119}", name):
                    raise ValueError(f"图标名必须为小写英文、数字、下划线或连字符 {name}")
                local_name = name
                if project:
                    name = f"{project_id}--{local_name}"
                elif "--" in name and name not in entries:
                    raise ValueError(f"双连字符为项目图标保留 {name}")
                if name in WINDOWS_RESERVED:
                    raise ValueError(f"系统保留文件名 {name}")
                if not isinstance(cat, str) or cat not in categories or not re.fullmatch(r"[a-z0-9-]+", cat):
                    raise ValueError(f"无效分类 {cat}")
                existing = entries.get(name)
                if name in seen or (existing and (existing.get("collection") != "custom"
                        or existing.get("project", "common") != project_id
                        or existing["category"] != cat or existing["name"] != name)):
                    raise ValueError(f"图标名与已有记录冲突 {name}")
                seen.add(name)
                dest = root / "icons" / cat / (name + ".svg")
                if any(p.is_symlink() for p in (dest, dest.parent, dest.parent.parent)):
                    raise ValueError(f"目标路径含符号链接 {dest}")
                if dest.exists() and not existing:
                    raise ValueError(f"目标已存在且未登记 {dest}")
                try:
                    svg, box, mode = validate_svg(item.get("svg"))
                except ValueError as err:
                    raise ValueError(f"{path.name} / {name} · {err}") from err
                label = item.get("label", local_name)
                tags = item.get("tags", [])
                if not isinstance(label, str) or not label.strip() or not isinstance(tags, list) or not all(isinstance(x,str) for x in tags):
                    raise ValueError(f"名称或标签格式无效 {name}")
                meta = dict(name=name, label=label.strip(), category=cat, tags=tags,
                            renderMode=mode, license="project-source", collection="custom", viewBox=box)
                if project:
                    meta["project"] = project_id
                data = svg.encode()
                different = not dest.exists() or dest.read_bytes() != data
                if different:
                    changes[dest] = data
                if project_changed or existing is None or any(existing.get(k) != v for k, v in meta.items()) or different:
                    count += 1
                if existing is None:
                    catalog["icons"].append(meta)
                else:
                    existing.update(meta)
        if count and not dry_run:
            changes[catalog_path] = (json.dumps(catalog, ensure_ascii=False, indent=2) + "\n").encode()
            save_batch(root, changes)
        return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--dry-run", action="store_true", help="仅检查，无写入")
    args = parser.parse_args()
    try:
        print(f"{'预检' if args.dry_run else '导入'}完成，变更 {ingest(args.source, ROOT, args.dry_run)} 项素材")
    except (ValueError, OSError) as err:
        sys.exit(f"导入失败：{err}")
