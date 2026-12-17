"""Extract the original embedded icon registry without executing any JavaScript."""
import argparse
import ast
import base64
import html
import json
import re
from pathlib import Path
import xml.etree.ElementTree as ET
from xml.sax.saxutils import quoteattr

ROOT = Path(__file__).resolve().parents[1]


def parse_icons(script):
    array = script.split("const icons = deepFreeze(", 1)[1].split("]);", 1)[0] + "]"
    # Match whole strings so comma-like SVG and label content survives untouched.
    tokens = r'"(?:[^"\\]|\\.)*"|,(?=\s*[}\]])'
    array = re.sub(tokens, lambda m: "" if m[0] == "," else m[0], array)
    return json.loads(array)


def metadata(icon):
    keys = ("name", "category", "tags", "renderMode", "license", "variant", "originalSize",
            "colorMode", "previewOnDark", "adaptation", "viewBox")
    result = {key: icon[key] for key in keys if key in icon}
    result["collection"] = icon.get("collection") or (
        "tdesign" if icon["source"].startswith("tdesign-") else "original")
    label = re.sub(r"^icon/", "", icon.get("label") or icon["name"])
    result["label"] = re.sub(r" [12]$", "", re.sub(r"^\d+px_", "", label))
    if icon.get("originalSvgBody"):
        result["hasOriginal"] = True
    return result


def svg_file(icon, original=False):
    body = icon.get("originalSvgBody" if original else "svgBody")
    if not body:
        shapes = []
        for shape in icon["shapes"]:
            attrs = " ".join(f"{k}={quoteattr(v)}" for k, v in shape["attrs"].items())
            shapes.append(f'<{shape["tag"]} {attrs}/>')
        body = "".join(shapes)
    xlink = ' xmlns:xlink="http://www.w3.org/1999/xlink"' if "xlink:" in body else ""
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg"{xlink} width="24" height="24" '
           f'viewBox={quoteattr(icon["viewBox"])} fill="none" stroke-width="2">{body}</svg>\n')
    ET.fromstring(svg)
    return svg


def extract(source, output):
    document = source.read_text(encoding="utf-8")
    script = document.split('data-embedded-source="icon-library-data.js">', 1)[1].split("</script>", 1)[0]
    categories = ast.literal_eval(script.split("const ICON_CATEGORIES = Object.freeze(", 1)[1].split(");", 1)[0])
    catalog = {"categories": [dict(id=i, label=z, english=e) for i, z, e in categories if i != "all"], "icons": []}
    files = {}
    names = set()
    for icon in parse_icons(script):
        if icon["status"] != "approved":
            continue
        item = metadata(icon)
        name, category = item["name"], item["category"]
        if name in names or not all(re.fullmatch(r"[\w-]+", s) for s in (name, category)):
            raise ValueError(f"Unsupported or repeated icon path: {category}/{name}")
        names.add(name)
        catalog["icons"].append(item)
        filename = Path(category, name + ".svg")
        files[Path("icons") / filename] = svg_file(icon)
        if item.get("hasOriginal"):
            files[Path("originals") / filename] = svg_file(icon, original=True)
    files[Path("catalog.json")] = json.dumps(catalog, ensure_ascii=False, indent=2) + "\n"
    logo = re.search(r'class="catalog-logo"[^>]*>\s*<img src="data:image/svg\+xml;base64,([^"]+)', document)
    files[Path("web/logo.svg")] = base64.b64decode(logo[1], validate=True).decode()
    ET.fromstring(files[Path("web/logo.svg")])
    notices = []
    for key in ("figma-icons", "tdesign-icons-vue-next"):
        notice = document.split(f"licenses/{key}.txt\n", 1)[1].split("\n\n\nlicenses/", 1)[0]
        notices.append(html.unescape(notice.strip()))
    files[Path("NOTICE.txt")] = "\n\n".join(notices) + "\n"
    # Preflight every existing destination before writing. Preserve imported files
    # and catalog additions when someone reruns this initial extraction.
    missing = []
    for relative, data in files.items():
        path = output / relative
        if path.exists():
            if path.read_bytes() != data.encode():
                raise FileExistsError(f"Existing file differs; preserving local changes: {path}")
        else:
            missing.append(path)
    for path in missing:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as target:
            target.write(files[path.relative_to(output)])
    return len(names)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT)
    args = parser.parse_args()
    print(f"{extract(args.source, args.output)} icons verified")
