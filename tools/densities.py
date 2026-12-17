"""Prepare immutable raster originals plus two alternate densities for one image."""
import base64
from io import BytesIO
import re
import xml.etree.ElementTree as ET

if __package__:
    from .images import dimensions, image_dimensions
    from .ingest import DENSITIES, STATIC_FORMATS, decode_image, validate_svg
else:
    from images import dimensions, image_dimensions
    from ingest import DENSITIES, STATIC_FORMATS, decode_image, validate_svg


def render_svg(root, size):
    try:
        import resvg_py
    except ImportError as exc:
        raise ValueError("渲染 SVG 需要安装 tools/requirements-images.txt 中的依赖") from exc
    # Set the actual viewport. Renderer zoom alone may retain the old canvas and crop the art.
    root.set("width", str(size[0]))
    root.set("height", str(size[1]))
    return resvg_py.svg_to_bytes(svg_string=ET.tostring(root, encoding="unicode"), skip_system_fonts=True)


def resize_raster(original, size, fmt):
    from PIL import Image
    resized = original.resize(size, Image.Resampling.LANCZOS)
    out = BytesIO()
    options = {"jpg": dict(quality=95, subsampling=0), "webp": dict(lossless=True), "png": {}}[fmt]
    if original.info.get("icc_profile"):
        options["icc_profile"] = original.info["icc_profile"]
    resized.save(out, format="JPEG" if fmt == "jpg" else fmt, **options)
    return out.getvalue()


def ensure_scales(item):
    """Fill missing densities in place. Native exports are validated by ingest, never re-encoded."""
    fmt = item.get("format")
    if fmt not in STATIC_FORMATS:
        return
    base = item.get("scale", 1)
    if type(base) is not int or base not in DENSITIES:
        raise ValueError("原件倍率须为整数 1、2 或 4")
    if "scales" in item:
        if not isinstance(item["scales"], dict) or set(item["scales"]) != {str(n) for n in DENSITIES if n != base}:
            raise ValueError("需提供另外两份倍率图片")
        return
    raw, w, h = decode_image(item.get("data"), fmt)
    vector = None
    if "svg" in item:
        if fmt != "png":
            raise ValueError("配套 SVG 需要 PNG 主文件")
        svg, box, _ = validate_svg(item["svg"])
        vw, vh = map(float, re.split(r"[\s,]+", box.strip())[2:])
        if "scale" not in item:
            base = next((n for n in DENSITIES if (n*vw, n*vh) == (w, h)), 1)
        # Unrelated viewBox proportions must not stretch or crop the original artwork.
        if abs(w*vh - h*vw) <= max(vw, vh)*0.5:
            vector = ET.fromstring(svg)
            vector.set("viewBox", box)
    sizes = {n: dimensions(*(max(1, (v*n + base//2)//base) for v in (w,h)))
             for n in DENSITIES if n != base}
    if vector is None:
        try:
            from PIL import Image
        except ImportError as exc:
            raise ValueError("生成图片倍率需要安装 tools/requirements-images.txt 中的依赖") from exc
        with Image.open(BytesIO(raw)) as source:
            original = source.convert("RGB" if fmt == "jpg" else "RGBA")
    variants = {}
    for target, size in sizes.items():
        if vector is not None:
            data = render_svg(vector, size)
            origin = "svg"
        else:
            data = resize_raster(original, size, fmt)
            origin = "upscaled" if target > base else "downsampled"
        if image_dimensions(data, fmt) != size:
            raise ValueError(f"{target}× 图片导出尺寸不符")
        variants[str(target)] = dict(data=base64.b64encode(data).decode("ascii"), source=origin)
    item.update(scale=base, scales=variants)
