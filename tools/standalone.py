"""Package an already-built Winner gallery as a portable offline HTML file."""
import base64
import gzip
import io
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile


BOOTSTRAP = r"""
async function startWinnerGallery() {
  'use strict';
  function bytes(id) {
    const node = document.getElementById(id);
    if (Uint8Array.fromBase64) return Uint8Array.fromBase64(node.textContent);
    const raw = atob(node.textContent);
    const data = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; i++) data[i] = raw.charCodeAt(i);
    return data;
  }
  async function unpack(id) {
    const stream = new Blob([bytes(id)]).stream().pipeThrough(new DecompressionStream('gzip'));
    return new Response(stream).json();
  }
  if (typeof DecompressionStream !== 'function') {
    throw Error('此浏览器无法解压离线图标库。请使用新版 Chrome、Edge、Firefox 或 Safari 打开。');
  }
  window.iconCatalog = await unpack('winner-catalog');
  const loaded = new Map();
  window.winnerOfflinePack = function(index) {
    if (!loaded.has(index)) loaded.set(index, unpack('winner-pack-' + index));
    return loaded.get(index);
  };
  const links = new Map();
  for (const link of document.querySelectorAll('[data-winner-asset]')) {
    const asset = link.dataset.winnerAsset;
    if (!links.has(asset)) {
      const source = document.getElementById(asset);
      if (!source) { link.hidden = true; continue; }
      const blob = new Blob([bytes(asset)], {type: source.dataset.mime});
      links.set(asset, URL.createObjectURL(blob));
    }
    link.href = links.get(asset);
    if (link.hasAttribute('download')) link.download = link.dataset.filename;
  }
"""
ON_ERROR = r"""
}
startWinnerGallery().catch(error => {
  const message = document.createElement('p');
  message.setAttribute('role', 'alert');
  message.textContent = '离线图标库打开失败。' + error.message;
  document.body.prepend(message);
});
"""


def read_assignment(path, name):
    text = path.read_text(encoding="utf-8").strip()
    prefix = name + "="
    if not text.startswith(prefix) or not text.endswith(";"):
        raise ValueError("Invalid data assignment in " + path.name)
    raw = text[len(prefix):-1]
    return raw, json.loads(raw)


def data_block(key, data, mime, compressed=False):
    if compressed:
        buf = io.BytesIO()
        # The filename, timestamp, and OS marker must be host-independent.
        with gzip.GzipFile(filename="", fileobj=buf, mode="wb", mtime=0) as archive:
            archive.write(data)
        data = buf.getvalue()
    payload = base64.b64encode(data).decode("ascii")
    return (f'<script type="application/octet-stream" id="{key}" data-mime="{mime}">'
            f'{payload}</script>')


def replace_once(html, token, replacement):
    if html.count(token) != 1:
        raise ValueError("Unexpected gallery template: " + token)
    return html.replace(token, replacement)


def make_standalone(dist: Path, target: Path):
    dist = Path(dist)
    target = Path(target)
    html = (dist / "index.html").read_text(encoding="utf-8")
    css = (dist / "style.css").read_text(encoding="utf-8")
    app = (dist / "app.js").read_text(encoding="utf-8")
    if re.search(r"</style\b", css, re.I):
        raise ValueError("Stylesheet contains an HTML end tag")
    if "window.winnerOfflinePack" not in app:
        raise ValueError("Gallery app is missing its offline pack loader")
    html = replace_once(html, '<link rel="stylesheet" href="style.css">', '<style>'+css+'</style>')
    for filename in ("app.js", "catalog.js"):
        html = replace_once(html, f'<script defer src="{filename}"></script>', "")
    logo = base64.b64encode((dist / "logo.svg").read_bytes()).decode("ascii")
    html = html.replace('"logo.svg"', '"data:image/svg+xml;base64,' + logo + '"')
    html = html.replace('href="./index.html"', 'href="#"')

    html = re.sub(r' *<a [^>]*id="download-web"[^>]*>.*?</a>', '', html)
    raw, catalog = read_assignment(dist / "catalog.js", "window.iconCatalog")
    blocks = [data_block("winner-catalog", raw.encode(), "application/json", True)]
    icons = len(catalog["icons"])
    per_pack = catalog["perPack"]
    icon_packs = (icons + per_pack - 1) // per_pack
    images = catalog.get("images", [])
    if (len(catalog["packs"]) != icon_packs + len(images) or
            any(image.get("pack") != icon_packs + i for i, image in enumerate(images))):
        raise ValueError("Gallery pack count or image pack index does not match the catalog")
    for index, relative in enumerate(catalog["packs"]):
        if not re.fullmatch(r"data/[0-9a-f]{16}\.js", relative):
            raise ValueError("Invalid gallery pack path")
        raw, items = read_assignment(dist / relative, f"window.iconPacks[{index}]")
        expected = min(per_pack, icons - index * per_pack) if index < icon_packs else 1
        if not isinstance(items, list) or len(items) != expected:
            raise ValueError("Gallery pack size does not match the catalog: " + relative)
        blocks.append(data_block(f"winner-pack-{index}", raw.encode(), "application/json", True))

    assets = [("winner-icons.zip", "winner-archive", "application/zip"),
              ("winner-figma.zip", "winner-plugin", "application/zip"),
              ("NOTICE.txt", "winner-notice", "text/plain;charset=utf-8"),
              ("sync.md", "winner-sync-doc", "text/plain;charset=utf-8")]
    for filename, key, mime in assets:
        # Keep local references inert until a Blob URL has been prepared.
        attr = f'href="#" data-winner-asset="{key}" data-filename="{filename}"'
        html = html.replace(f'href="{filename}"', attr)
        if filename == "sync.md":
            html = re.sub(r'href="(?:https://github\.com/[^"]+/|(?:\./)?docs/)sync\.md"', attr, html)
        if filename == "winner-figma.zip" and not catalog.get("hasPlugin"):
            continue
        path = dist / filename
        if filename == "sync.md" and not path.exists():
            continue
        blocks.append(data_block(key, path.read_bytes(), mime))

    # Only the trusted application code runs. Icon strings, labels and ZIP
    # bytes stay in inert base64 blocks, including literal HTML end tags.
    safe_app = re.sub(r"</script", lambda m: "<\\/" + m.group()[2:], app, flags=re.I)
    # Avoid double-escaped script text when the SDK contains both a comment
    # opener and a script tag in its parsing expressions.
    safe_app = safe_app.replace("<!--", r"\x3c!--")
    code = "<script>\n" + BOOTSTRAP + safe_app + ON_ERROR + "\n</script>"
    html = replace_once(html, "</body>", "\n".join(blocks) + "\n" + code + "\n</body>")
    file = NamedTemporaryFile(dir=target.parent, prefix=".winner-standalone-", delete=False)
    temporary = Path(file.name)
    try:
        with file:
            file.write(html.encode("utf-8"))
        temporary.chmod(target.stat().st_mode & 0o777 if target.exists() else 0o644)
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
