import base64
from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO
from pathlib import Path
import tempfile
import unittest

from PIL import Image

from tools.densities import ensure_scales
from tools.images import image_dimensions

ROOT = Path(__file__).resolve().parents[1]
spec = spec_from_file_location("prepare", ROOT/".agents/skills/winner-icon-sync/scripts/prepare.py")
prepare = module_from_spec(spec)
spec.loader.exec_module(prepare)


def raster(size, fmt="png"):
    out = BytesIO()
    image = Image.new("RGBA", size, (255,0,0,128))
    if fmt == "jpg":
        image = image.convert("RGB")
    image.save(out, format="JPEG" if fmt == "jpg" else fmt)
    return out.getvalue()


def item(size, fmt="png", **keys):
    return dict(format=fmt, data=base64.b64encode(raster(size,fmt)).decode(), **keys)


class StaticDensities(unittest.TestCase):
    def test_original_is_byte_exact_and_each_size_is_generated_from_it(self):
        for fmt in ("png","jpg","webp"):
            for base in (1,2,4):
                row = item((3*base,2*base),fmt,scale=base)
                before = row["data"]
                ensure_scales(row)
                self.assertEqual(row["data"],before)
                self.assertEqual(set(row["scales"]), {"1","2","4"}-{str(base)})
                for key,record in row["scales"].items():
                    scale = int(key)
                    data = base64.b64decode(record["data"])
                    self.assertEqual(image_dimensions(data,fmt),(3*scale,2*scale))
                    self.assertEqual(record["source"],"downsampled" if scale < base else "upscaled")
                    if fmt != "jpg":
                        self.assertEqual(Image.open(BytesIO(data)).convert("RGBA").getpixel((0,0))[3],128)
                snapshot = repr(row)
                ensure_scales(row)
                self.assertEqual(repr(row),snapshot)

    def test_use_valid_svg_at_target_canvas_and_infer_original_density(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="12" height="8" viewBox="0 0 12 8">'
               '<rect fill="blue" x="8" y="0" width="4" height="8"/></svg>')
        row = item((24,16),svg=svg)
        ensure_scales(row)
        self.assertEqual(row["scale"],2)
        for key in ("1","4"):
            variant = row["scales"][key]
            self.assertEqual(variant["source"],"svg")
            im = Image.open(BytesIO(base64.b64decode(variant["data"]))).convert("RGBA")
            self.assertEqual(im.size,(12*int(key),8*int(key)))
            self.assertEqual(im.getpixel((0,0))[3],0)
            self.assertEqual(im.getpixel((im.width-1,im.height-1)),(0,0,255,255))
        with self.assertRaises(ValueError):
            ensure_scales(item((12,8),svg=svg.replace("<rect",'<rect href="file:///test"')))

    def test_exclude_icons_svg_and_motion(self):
        for row in (dict(svg="x"),dict(format="gif"),dict(format="mp4"),dict(format="svg")):
            before = row.copy()
            ensure_scales(row)
            self.assertEqual(before,row)

    def test_invalid_scales_and_oversized_output_fail_before_render(self):
        for options in (dict(scale=True),dict(scale=3),dict(scales={"2":{}})):
            with self.assertRaises(ValueError):
                ensure_scales(item((4,2),**options))
        with self.assertRaisesRegex(ValueError,"尺寸"):
            ensure_scales(item((4097,2)))

    def test_figma_inventory_keeps_one_image_and_native_files(self):
        node = dict(id="1:2",label="品牌标识",file="mark@2x.png",
                    scaleFiles={"1":"mark.png","4":"mark@4x.png"})
        payload = dict(link="https://www.figma.com/design/abc/Project",nodes=[node])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for k,path in [(1,"mark.png"),(2,node["file"]),(4,"mark@4x.png")]:
                (root/path).write_bytes(raster((3*k,2*k)))
            def get_row():
                package = prepare.prepare(payload,root,dict(categories=[],icons=[]))
                entry, = package["images"]
                return entry
            row = get_row()
            self.assertEqual(row["scale"],2)
            for key,file in node["scaleFiles"].items():
                self.assertEqual(row["scales"][key]["source"],"figma")
                self.assertEqual(base64.b64decode(row["scales"][key]["data"]),(root/file).read_bytes())
            for bad in [{"2":"mark.png"},{"1":"../x.png","4":"mark.png"},{"1":"mark.png","4":"alias.png"}]:
                if "alias.png" in bad.values():
                    (root/"alias.png").symlink_to(root/"mark@4x.png")
                node["scaleFiles"] = bad
                with self.assertRaises(ValueError):
                    get_row()
            node.pop("scaleFiles")
            self.assertEqual(get_row()["scale"],2)
            node["file"] = "mark.gif"
            (root/"mark.gif").write_bytes(b"GIF89a")
            node["scale"] = 1
            with self.assertRaises(ValueError):
                get_row()
