import unittest

from shorts_captions import captions as cap
from tests.helpers import words_from


class StripAndFold(unittest.TestCase):
    def test_strip_punct_keeps_accents_and_capitals(self):
        self.assertEqual(cap.strip_punct("¿Notion,"), "Notion")
        self.assertEqual(cap.strip_punct("¡Adiós!"), "Adiós")
        self.assertEqual(cap.strip_punct("week."), "week")

    def test_fold_ignores_accents_and_case(self):
        self.assertEqual(cap.fold("Según"), "segun")
        self.assertEqual(cap.fold("CapCut"), "capcut")


class ChunkCards(unittest.TestCase):
    def setUp(self):
        text = ("Here's how I make a whole week of videos in one afternoon. "
                "I plan everything on Sunday morning, then I record it all at once.")
        self.words = words_from(text)
        self.cards = cap.chunk_cards(self.words)

    def test_cards_have_no_punctuation(self):
        for c in self.cards:
            for ch in ",.;:!?":
                self.assertNotIn(ch, c["text"])

    def test_cards_hold_at_most_five_words(self):
        for c in self.cards:
            self.assertLessEqual(len(c["words"]), 5)
            self.assertGreaterEqual(len(c["words"]), 1)

    def test_every_word_is_kept_in_order(self):
        joined = " ".join(w["text"] for c in self.cards for w in c["words"])
        expected = " ".join(cap.strip_punct(w["text"]) for w in self.words)
        self.assertEqual(joined, expected)

    def test_card_times_come_from_words(self):
        for c in self.cards:
            self.assertEqual(c["start"], c["words"][0]["start"])
            self.assertEqual(c["end"], c["words"][-1]["end"])

    def test_cards_never_cross_a_sentence_end(self):
        first_sentence_end = next(w["end"] for w in self.words if w["text"].endswith("."))
        for c in self.cards:
            self.assertFalse(c["start"] < first_sentence_end < c["end"])

    def test_cards_never_cross_a_pause(self):
        words = words_from("one two three", step=0.3) + words_from("four five six", start=3.0)
        cards = cap.chunk_cards(words)
        self.assertEqual([c["text"] for c in cards], ["One two three", "Four five six"])

    def test_card_does_not_end_on_a_function_word(self):
        words = words_from("I keep my notes in the cloud for the whole team")
        cards = cap.chunk_cards(words)
        for c in cards[:-1]:
            self.assertNotIn(cap.fold(c["words"][-1]["text"]), {"the", "in", "for", "my"})

    def test_multi_word_tool_is_never_split(self):
        words = words_from("then I save the final files in Google Drive every day")
        cards = cap.chunk_cards(words)
        for c in cards:
            ws = [w["text"] for w in c["words"]]
            if "Google" in ws:
                self.assertIn("Drive", ws)

    def test_two_tools_never_share_a_card(self):
        words = words_from("Notion Figma CapCut Canva")
        for c in cap.chunk_cards(words):
            hits = [w for w in c["words"] if cap.fold(w["text"]) in cap.folded(cap.DEFAULT_TOOLS)]
            self.assertLessEqual(len(hits), 1)

    def test_spanish_function_words(self):
        words = words_from("Hoy les enseño mis cosas para la semana completa")
        cards = cap.chunk_cards(words, language="es")
        self.assertGreater(len(cards), 1)
        for c in cards[:-1]:
            self.assertNotIn(cap.fold(c["words"][-1]["text"]), {"para", "la", "mis"})


class ShiftWords(unittest.TestCase):
    def test_shift_moves_and_drops(self):
        words = [{"text": "a", "start": 0.1, "end": 0.2},
                 {"text": "b", "start": 1.0, "end": 1.2}]
        out = cap.shift_words(words, 0.75)
        self.assertEqual(len(out), 1)
        self.assertAlmostEqual(out[0]["start"], 0.25)
        self.assertAlmostEqual(out[0]["end"], 0.45)


if __name__ == "__main__":
    unittest.main()
