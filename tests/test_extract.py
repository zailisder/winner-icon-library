import unittest
import xml.etree.ElementTree as ET
from tools.extract import parse_icons, svg_file, metadata


class ExtractionTests(unittest.TestCase):
    def test_js_trailing_commas_do_not_change_quoted_text(self):
        self.assertEqual(parse_icons('const icons = deepFreeze([{"label":",}",},]);'), [{"label": ",}"}])

    def test_shape_geometry_and_attributes(self):
        icon = {"viewBox": "0 0 16 16", "shapes": [{"tag": "path", "attrs": {"d": "M0 0", "fill": "currentColor"}}]}
        svg = ET.fromstring(svg_file(icon))
        self.assertEqual(svg.attrib["viewBox"], icon["viewBox"])
        self.assertEqual(svg[0].attrib, icon["shapes"][0]["attrs"])

    def test_safe_metadata_and_label(self):
        icon = dict(name="home", label="icon/24px_Home 2", tags=[], category="general", renderMode="fill", license="project-source", source="Figma", sourceNodeId="42")
        item = metadata(icon)
        self.assertEqual(item["label"], "Home")
        self.assertEqual(item["collection"], "original")
        self.assertNotIn("sourceNodeId", item)
