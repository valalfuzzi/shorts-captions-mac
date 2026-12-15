import unittest

from shorts_captions import board, render, safe_zones, theme
from shorts_captions import captions as cap
from tests.helpers import words_from


def make_overlay():
    text = ("Here's how I make a week of videos. Use Notion to plan. "
            "Use Figma to design. Use CapCut to edit. "
            "My kit is a tripod, a microphone, a softbox and a notebook. "
            "Then everything goes to Google Drive. See you next week. Bye!")
    words = words_from(text)
    cards = cap.chunk_cards(words)
    bd = board.build(cards, duration=words[-1]["end"] + 0.5, words=words,
                     name="Your Name", handle="@yourhandle")
    bands, _ = safe_zones.clamp_bands()
    return render.Overlay(bd, theme.load(), bands), bd


def opaque_rows(img):
    alpha = img.getchannel("A")
    box = alpha.getbbox()
    return box


class Easing(unittest.TestCase):
    def test_endpoints(self):
        for f in (render.back_out, render.power3_in, render.power2_out):
            self.assertAlmostEqual(f(0), 0.0, places=6)
            self.assertAlmostEqual(f(1), 1.0, places=6)

    def test_back_out_overshoots(self):
        self.assertGreater(max(render.back_out(x / 20, 2.4) for x in range(21)), 1.0)


class Frames(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ov, cls.bd = make_overlay()

    def test_frame_size_and_mode(self):
        img = self.ov.frame(0.5)
        self.assertEqual(img.size, (1080, 1920))
        self.assertEqual(img.mode, "RGBA")

    def test_caption_sits_in_the_caption_band(self):
        c = self.bd["captions"][-1]
        t = (c["start"] + c["show_until"]) / 2
        if self.bd["closing"] and t >= self.bd["closing"]["start"]:
            t = c["start"] + 0.3
        img = self.ov.frame(t)
        bottom = img.crop((0, 1300, 1080, 1920)).getchannel("A").getbbox()
        self.assertIsNotNone(bottom)
        self.assertLessEqual(1300 + bottom[3], safe_zones.CAPTION_BOTTOM_MAX + 20)

    def test_nothing_drawn_in_the_app_ui_zones(self):
        for n in range(0, self.ov.n_frames(), 10):
            img = self.ov.frame(n / 30)
            box = img.getchannel("A").getbbox()
            if box:
                self.assertGreaterEqual(box[1], safe_zones.TOP_MIN - 60, f"t={n / 30}")
                self.assertLessEqual(box[3], safe_zones.CAPTION_BOTTOM_MAX + 30, f"t={n / 30}")

    def test_toolbox_is_on_screen_during_its_beat(self):
        tb = self.bd["toolbox"]
        img = self.ov.frame(tb["items"][-1]["at"] + 0.5)
        top = img.crop((0, 150, 1080, 700)).getchannel("A").getbbox()
        self.assertIsNotNone(top)

    def test_frames_stream_has_the_right_count_and_size(self):
        frames = list(self.ov.frames())
        self.assertEqual(len(frames), self.ov.n_frames())
        self.assertEqual(len(frames[0]), 1080 * 1920 * 4)

    def test_outline_style_renders(self):
        t = theme.load()
        t["caption_style"] = "outline"
        bands, _ = safe_zones.clamp_bands()
        ov = render.Overlay(self.bd, t, bands)
        c = self.bd["captions"][0]
        self.assertIsNotNone(ov.frame(c["start"] + 0.3).getchannel("A").getbbox())


class Wrap(unittest.TestCase):
    def test_balanced_wrap_avoids_an_orphan(self):
        f = render.font(theme.load()["font"], 68)
        words = "of videos in one afternoon".split()
        greedy = render.wrap(words, f, 700)
        balanced = render.balanced_wrap(words, f, 700)
        self.assertEqual(len(greedy), len(balanced))
        self.assertGreater(len(balanced[-1]), 1)


if __name__ == "__main__":
    unittest.main()
