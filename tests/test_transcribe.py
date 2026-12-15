import tempfile
import unittest
from pathlib import Path
from unittest import mock

from shorts_captions import transcribe as tr


def fake_ffmpeg(cmd, check=True, **kw):
    """Stand-in for ffmpeg: the segment call writes two empty chunk files."""
    if "segment" in cmd:
        out = Path(cmd[-1]).parent
        (out / "c_000.wav").write_bytes(b"")
        (out / "c_001.wav").write_bytes(b"")
    return mock.Mock(returncode=0)


class Chunks(unittest.TestCase):
    def test_ten_minute_pieces(self):
        self.assertEqual(tr.chunk_offsets(30), [0.0])
        self.assertEqual(tr.chunk_offsets(600), [0.0])
        self.assertEqual(tr.chunk_offsets(601), [0.0, 600.0])
        self.assertEqual(tr.chunk_offsets(1500), [0.0, 600.0, 1200.0])

    def test_words_move_to_the_full_clock(self):
        result = {"segments": [{"words": [{"word": " Hello,", "start": 1.0, "end": 1.4},
                                          {"word": " ", "start": 1.4, "end": 1.5}]}]}
        words = tr.words_from_result(result, offset=600)
        self.assertEqual(words, [{"text": "Hello,", "start": 601.0, "end": 601.4}])


class VocabPrompt(unittest.TestCase):
    def test_names_become_a_finished_sentence(self):
        self.assertEqual(tr.vocab_prompt(["Notion", " Figma "]), "Notion, Figma.")

    def test_no_names_means_no_prompt(self):
        self.assertIsNone(tr.vocab_prompt([]))


class Transcribe(unittest.TestCase):
    def test_stubbed_run_merges_pieces_and_caches(self):
        work = Path(tempfile.mkdtemp())
        video = work / "clip.mov"
        video.write_bytes(b"not really a video")
        calls = []

        def run(audio, **kw):
            calls.append(kw)
            return {"language": "en",
                    "segments": [{"words": [{"word": "hi", "start": 0.5, "end": 0.8}]}]}

        with mock.patch.object(tr.subprocess, "run", side_effect=fake_ffmpeg), \
                mock.patch("builtins.print"):
            data = tr.transcribe(video, work, run=run)
        self.assertEqual(data["language"], "en")
        self.assertEqual([w["start"] for w in data["words"]], [0.5, 600.5])
        self.assertTrue(all(c["word_timestamps"] for c in calls))
        # the second piece reuses the language found in the first
        self.assertEqual(calls[1]["language"], "en")

        def boom(*a, **k):
            raise AssertionError("should have used the cache")
        again = tr.transcribe(video, work, run=boom)
        self.assertEqual(again, data)

    def test_offline_once_the_model_is_local(self):
        with mock.patch.object(tr, "local_snapshot", return_value="/tmp/snap"), \
                mock.patch.dict(tr.os.environ, {}, clear=False):
            tr.os.environ.pop("HF_HUB_OFFLINE", None)
            self.assertEqual(tr.model_path(), "/tmp/snap")
            self.assertEqual(tr.os.environ["HF_HUB_OFFLINE"], "1")

    def test_first_run_downloads_by_name(self):
        with mock.patch.object(tr, "local_snapshot", return_value=None), \
                mock.patch("builtins.print"):
            self.assertEqual(tr.model_path(), tr.MODEL_REPO)


if __name__ == "__main__":
    unittest.main()
