"""Reconcile an independent frame scan with the files about to be imported."""
import base64
import hashlib
import json
import re
from urllib.parse import parse_qs, unquote, urlsplit


def node_id(value):
    value = unquote(str(value)).replace("-", ":")
    if not re.fullmatch(r"I?\d+:\d+(?:;I?\d+:\d+)*", value):
        raise ValueError("扫描或清单中的节点编号无效 " + value)
    return value


def read_pages(scan, link):
    pages = scan if isinstance(scan, list) else [scan]
    if not pages or not all(isinstance(p, dict) for p in pages):
        raise ValueError("图片扫描结果为空或格式无效")
    first = pages[0]
    root = node_id(first.get("rootId"))
    target = parse_qs(urlsplit(link).query).get("node-id")
    if target and root != node_id(target[0]):
        raise ValueError("图片扫描范围与设计链接不同")
    total, scanned = first.get("total"), first.get("scanned")
    if type(scanned) is not int or scanned < 1 or type(total) is not int or not 0 <= total <= scanned:
        raise ValueError("图片扫描未完成或计数错误")
    found = {}
    for index, page in enumerate(pages):
        if page.get("scanVersion") != 2:
            raise ValueError("请用当前 scan-images.js 重新扫描 GIF、视频和图片")
        rows = page.get("candidates")
        if (node_id(page.get("rootId")) != root or page.get("total") != total
                or page.get("scanned") != scanned or not isinstance(rows, list)
                or page.get("offset", 0) != len(found) or (not rows and (total or index))):
            raise ValueError("图片扫描分页不连续或范围不一致")
        for row in rows:
            if not isinstance(row, dict) or row.get("reason") not in ("export", "fill", "semantic"):
                raise ValueError("图片扫描候选缺少来源")
            key = node_id(row.get("id"))
            if key in found:
                raise ValueError("图片扫描节点重复 " + key)
            if row.get("formatConflict") or row.get("requiredFormats"):
                raise ValueError("图片扫描发现不同动态格式，请拆分素材节点 " + key)
            suffix = re.search(r"\.(gif|mp4)$", str(row.get("name", "")).strip(), re.I)
            if suffix and row.get("requiredFormat") != suffix[1].lower():
                raise ValueError("图片扫描缺少动态格式 " + key)
            found[key] = row
        expected = len(found) if index < len(pages)-1 else None
        if "nextOffset" not in page or page["nextOffset"] != expected:
            raise ValueError("图片扫描未完成，请按 nextOffset 获取其余分页")
    if len(found) != total:
        raise ValueError("图片扫描缺页，请补齐所有候选")
    for counter, flag in (("unverifiedSourceCount","sourceFormatUnverified"),
                          ("formatConflictCount","formatConflict")):
        count = sum(bool(row.get(flag)) for row in found.values())
        if any(page.get(counter, count) != count for page in pages):
            raise ValueError("图片扫描统计与候选不一致 " + counter)
    return found


def small_vector(row):
    return (row.get("iconSizedVector") is True and row["reason"] == "export"
            and all(type(row.get(k)) in (float, int) and 0 < row[k] <= 64 for k in ("width", "height"))
            and not any(row.get(k) for k in ("requiredFormat","sourceFormatUnverified","formatConflict")))


def audit_images(data, folder, catalog, package, repo, local_name):
    scope = data.get("scope", "all")
    reason = data.get("scopeReason", "")
    skipped = data.get("skippedImages", [])
    if scope not in ("all", "images-only", "icons-only") or not isinstance(skipped, list):
        raise ValueError("scope 或 skippedImages 无效")
    scan = None
    candidates = {}
    if scope != "all" and (not isinstance(reason, str) or not reason.strip()):
        raise ValueError("请在 scopeReason 中记录用户对导出范围的原话")
    if scope == "icons-only":
        if package.get("images") or skipped:
            raise ValueError("仅当用户明确要求只导图标时，填写 scopeReason 原话并只提交 SVG")
    else:
        if scope == "images-only" and package["icons"]:
            raise ValueError("仅图片批次中不能包含 SVG")
        path = folder / "image-scan.json"
        if not path.is_file() or path.is_symlink():
            raise ValueError("缺少 image-scan.json，请先运行 scan-images.js 独立扫描图片")
        scan = json.loads(path.read_text(encoding="utf-8"))
        candidates = read_pages(scan, data["link"])

    project = package["project"]["id"]
    files = {item["name"]:item for item in package.get("images", [])}
    exported = {key:item["format"] for key,item in files.items()}
    # If the Figma sandbox could not read a paint, allow an independent,
    # local rawImages download to establish the source format. Never ship it.
    verified = {}
    for node in data["nodes"]:
        if "sourceFile" not in node:
            continue
        path = (folder / node["sourceFile"]).resolve(strict=True)
        if not path.is_relative_to(folder.resolve()) or not path.is_file():
            raise ValueError("原始填充须在临时批次目录内")
        key = node_id(node["id"])
        with path.open("rb") as stream:
            head = stream.read(12)
        if head.startswith((b"GIF87a",b"GIF89a")):
            verified[key] = "gif"
        elif head[4:8] == b"ftyp":
            verified[key] = "mp4"
        elif (head.startswith((b"\x89PNG\r\n\x1a\n",b"\xff\xd8\xff"))
                or (head.startswith(b"RIFF") and head[8:12] == b"WEBP")):
            verified[key] = "static"
        else:
            raise ValueError("原始填充格式无法核实 " + key)
    icons = {item["name"] for item in package["icons"]}
    old = {item["name"]:item for item in catalog["icons"]
           if item.get("project") == project and item.get("collection") == "custom"}

    def has_svg(name):
        if name in icons:
            return True
        prior = old.get(project + "--" + name)
        return prior and (repo / "icons" / prior["category"] / (prior["name"] + ".svg")).is_file()

    exclusions = set()
    duplicates = {}
    for item in skipped:
        if not isinstance(item, dict):
            raise ValueError("请逐项填写图片跳过依据")
        key = node_id(item.get("id"))
        why, detail = item.get("reason"), item.get("detail")
        if (key not in candidates or key in exclusions or local_name(key) in exported
                or why not in ("private", "ui", "fragment", "duplicate")
                or not isinstance(detail, str) or not detail.strip()):
            raise ValueError("图片跳过记录无效 " + key)
        if why == "duplicate":
            duplicates[key] = local_name(node_id(item.get("duplicateOf")))
            fmt = exported.get(duplicates[key])
            if not fmt or candidates[key].get("requiredFormat", fmt) != fmt:
                raise ValueError("重复图片须指向本批已导出的同格式素材 " + key)
        exclusions.add(key)

    covered = delivered = 0
    missing = []
    for key, row in candidates.items():
        if key in exclusions and key not in duplicates:
            continue
        name = duplicates.get(key, local_name(key))
        fmt = exported.get(name)
        required = row.get("requiredFormat")
        if verified.get(key) in ("gif", "mp4"):
            if required and required != verified[key]:
                raise ValueError("原始文件与图片扫描的动态格式不一致 " + key)
            required = verified[key]
        if required and (required not in ("gif","mp4") or fmt != required):
            missing.append(f"{key} 需 {str(required).upper()} 原件")
        elif row.get("sourceFormatUnverified") and key not in verified:
            missing.append(f"{key} 原始格式未确认，请核实填充文件是否为动图")
        elif fmt:
            if row.get("gifChecksums"):
                # Match Figma's original image identifier. This is a content
                # comparison only; the identifier stays outside the library.
                content = base64.b64decode(files[name]["data"])
                if row["gifChecksums"] != [hashlib.sha1(content).hexdigest()]:
                    raise ValueError("GIF 原件校验不一致，请从 rawImages 按填充匹配 " + key)
            if key not in duplicates:
                delivered += 1
        elif scope == "all" and small_vector(row) and has_svg(name):
            covered += 1
        else:
            missing.append(key)
    if missing:
        raise ValueError(f"图片漏导 {len(missing)} 项，禁止同步。" + "、".join(missing))
    review = json.dumps([data["link"], scope, reason, scan, skipped, verified], sort_keys=True).encode()
    return dict(scope=scope, candidates=len(candidates), coveredBySvg=covered, exported=delivered,
                skipped=len(exclusions), digest=hashlib.sha256(review).hexdigest())
