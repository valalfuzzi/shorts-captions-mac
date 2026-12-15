import tempfile
import unittest
from pathlib import Path

from shorts_captions import media


class Trim(unittest.TestCase):
    def test_keeps_a_quarter_second_before_the_first_word(self):
        self.assertAlmostEqual(media.trim_offset([{"start": 1.5}]), 1.25)

    def test_custom_lead(self):
        self.assertAlmostEqual(media.trim_offset([{"start": 2.0}], lead=0.5), 1.5)

    def test_short_silence_is_left_alone(self):
        self.assertEqual(media.trim_offset([{"start": 0.5}]), 0.0)

    def test_no_words(self):
        self.assertEqual(media.trim_offset([]), 0.0)


class Command(unittest.TestCase):
    def cmd(self, **kw):
        base = dict(offset=1.25, duration=20.0, fps=30, has_audio=True, voice=True,
                    preview=False)
        base.update(kw)
        return media.compose_cmd(Path("in.mov"), Path("out.mp4"), **base)

    def test_seeks_past_the_silence(self):
        c = self.cmd()
        self.assertEqual(c[c.index("-ss") + 1], "1.250")
        self.assertNotIn("-ss", self.cmd(offset=0))

    def test_voice_chain_then_loudness(self):
        graph = self.cmd()[self.cmd().index("-filter_complex") + 1]
        self.assertIn("highpass=f=80", graph)
        self.assertIn("equalizer=f=3000", graph)
        self.assertLess(graph.index("acompressor"), graph.index("loudnorm=I=-14"))

    def test_plain_audio_still_normalizes(self):
        graph = self.cmd(voice=False)[self.cmd(voice=False).index("-filter_complex") + 1]
        self.assertNotIn("highpass", graph)
        self.assertIn("loudnorm", graph)

    def test_overlay_comes_from_stdin_as_rgba(self):
        c = self.cmd()
        self.assertIn("rgba", c)
        self.assertEqual(c[c.index("-i", c.index("rawvideo")) + 1], "-")

    def test_no_audio_no_audio_map(self):
        c = self.cmd(has_audio=False)
        self.assertNotIn("[a]", " ".join(c))


class Versions(unittest.TestCase):
    def test_never_overwrites(self):
        d = Path(tempfile.mkdtemp())
        first = media.next_version(d, "clip")
        self.assertEqual(first.name, "clip - short.mp4")
        first.touch()
        second = media.next_version(d, "clip")
        self.assertEqual(second.name, "clip - short v2.mp4")
        second.touch()
        self.assertEqual(media.next_version(d, "clip").name, "clip - short v3.mp4")


if __name__ == "__main__":
    unittest.main()
