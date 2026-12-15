import json
import tempfile
import unittest
from pathlib import Path

from shorts_captions import theme as th


class Theme(unittest.TestCase):
    def write(self, data):
        d = tempfile.mkdtemp()
        p = Path(d) / "theme.json"
        p.write_text(json.dumps(data) if not isinstance(data, str) else data)
        return p

    def test_defaults_load_with_bundled_font(self):
        t = th.load()
        self.assertTrue(t["font"].endswith("Poppins-ExtraBold.ttf"))
        self.assertTrue(Path(t["font"]).is_file())

    def test_repo_theme_file_is_valid(self):
        t = th.load(th.REPO / "theme.json")
        self.assertEqual(t["caption_style"], "plate")

    def test_partial_theme_keeps_defaults(self):
        t = th.load(self.write({"highlight": "#00E0FF"}))
        self.assertEqual(t["highlight"], "#00E0FF")
        self.assertEqual(t["accent"], th.DEFAULTS["accent"])

    def test_bad_color(self):
        with self.assertRaises(th.ThemeError):
            th.load(self.write({"accent": "purple"}))

    def test_bad_tag_color(self):
        with self.assertRaises(th.ThemeError):
            th.load(self.write({"tag_colors": ["#FFFFFF", "nope"]}))

    def test_unknown_key(self):
        with self.assertRaises(th.ThemeError):
            th.load(self.write({"colour": "#FFFFFF"}))

    def test_bad_style_and_size(self):
        with self.assertRaises(th.ThemeError):
            th.load(self.write({"caption_style": "neon"}))
        with self.assertRaises(th.ThemeError):
            th.load(self.write({"caption_size": 500}))

    def test_not_json(self):
        with self.assertRaises(th.ThemeError):
            th.load(self.write("{not json"))

    def test_missing_file(self):
        with self.assertRaises(th.ThemeError):
            th.load("/no/such/theme.json")

    def test_missing_font_falls_back(self):
        t = th.load(self.write({"font": "fonts/DoesNotExist.ttf"}))
        self.assertTrue(Path(t["font"]).is_file())

    def test_hex_to_rgba(self):
        self.assertEqual(th.hex_to_rgba("#FF0080"), (255, 0, 128, 255))
        self.assertEqual(th.hex_to_rgba("#FF008040"), (255, 0, 128, 64))


if __name__ == "__main__":
    unittest.main()
