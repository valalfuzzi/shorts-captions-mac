import unittest

from shorts_captions import safe_zones as sz


class Bands(unittest.TestCase):
    def test_defaults_are_inside_the_safe_area(self):
        bands, notes = sz.clamp_bands()
        self.assertEqual(notes, [])
        self.assertTrue(sz.inside_safe_area(bands["caption_top"], sz.HEIGHTS["caption"]))
        for key, lane in (("hook_top", "hook"), ("top_top", "top"), ("closing_top", "closing")):
            self.assertTrue(sz.inside_safe_area(bands[key], sz.HEIGHTS[lane]))

    def test_captions_stay_above_the_app_buttons(self):
        bands, notes = sz.clamp_bands({"caption_top": 1800})
        self.assertLessEqual(bands["caption_top"] + sz.HEIGHTS["caption"], sz.CAPTION_BOTTOM_MAX)
        self.assertEqual(len(notes), 1)

    def test_nothing_goes_under_the_status_bar(self):
        bands, _ = sz.clamp_bands({"caption_top": 20, "top_top": 10})
        self.assertGreaterEqual(bands["caption_top"], sz.TOP_MIN)
        self.assertGreaterEqual(bands["top_top"], sz.TOP_MIN)

    def test_graphics_stay_above_the_captions(self):
        bands, _ = sz.clamp_bands({"top_top": 1300})
        self.assertLessEqual(bands["top_top"] + sz.HEIGHTS["top"], bands["caption_top"])

    def test_none_means_default(self):
        bands, _ = sz.clamp_bands({"caption_top": None})
        self.assertEqual(bands["caption_top"], sz.DEFAULT_BANDS["caption_top"])

    def test_side_margin(self):
        bands, _ = sz.clamp_bands()
        self.assertEqual(bands["side"], sz.SIDE)


if __name__ == "__main__":
    unittest.main()
