import unittest

from shorts_captions import board
from shorts_captions import captions as cap
from tests.helpers import words_from

TERMS = cap.folded(cap.DEFAULT_TOOLS)


def card(text, start, step=0.3):
    ws = [{"text": t, "start": round(start + i * step, 3), "end": round(start + i * step + 0.25, 3)}
          for i, t in enumerate(text.split())]
    return {"text": text, "start": ws[0]["start"], "end": ws[-1]["end"], "words": ws}


class Toolbox(unittest.TestCase):
    def test_detects_sentences_that_start_alike(self):
        cards = [card("Here is my week", 0), card("Use Notion to plan", 1.5),
                 card("Use Figma to design", 3.0), card("Use CapCut to edit", 4.5),
                 card("See you soon", 6.5)]
        self.assertEqual(board.detect_enumeration(cards), [1, 2, 3])

    def test_no_run_means_no_toolbox(self):
        cards = [card("Here is my week", 0), card("It starts on Monday", 1.5),
                 card("Then I rest", 3.0)]
        self.assertEqual(board.detect_enumeration(cards), [])

    def test_a_long_pause_breaks_the_run(self):
        cards = [card("Use Notion to plan", 0), card("Use Figma to design", 5.0)]
        self.assertEqual(board.detect_enumeration(cards), [])

    def test_labels_are_the_named_tools(self):
        cards = [card("Use Notion to plan", 0), card("Use Figma to design", 1.5)]
        items = board.enumeration_items(cards, [0, 1], TERMS, board.lang_mod.get("en"))
        self.assertEqual([i["label"] for i in items], ["Notion", "Figma"])

    def test_dull_labels_reject_the_toolbox(self):
        cards = [card("So it is", 0), card("So it was", 1.2)]
        items = board.enumeration_items(cards, [0, 1], TERMS, board.lang_mod.get("en"))
        self.assertIsNone(items)


class Checklist(unittest.TestCase):
    def test_list_inside_a_sentence(self):
        words = words_from("My filming kit is a tripod, a microphone, a softbox and a notebook.")
        runs = board.detect_checklist(words)
        self.assertEqual(len(runs), 1)
        self.assertEqual([i["label"] for i in runs[0]["items"]],
                         ["tripod", "microphone", "softbox", "notebook"])

    def test_items_tick_when_the_word_is_said(self):
        words = words_from("I pack a tripod, a microphone, and a notebook.")
        run = board.detect_checklist(words)[0]
        said = {w["text"].strip(",."): w["start"] for w in words}
        for it in run["items"]:
            self.assertEqual(it["at"], said[it["label"]])

    def test_ordinary_sentence_is_not_a_list(self):
        words = words_from("Honestly, I think this works, mostly because it is simple.")
        self.assertEqual(board.detect_checklist(words), [])

    def test_two_items_are_not_enough(self):
        words = words_from("I bring a tripod, and a microphone.")
        self.assertEqual(board.detect_checklist(words), [])

    def test_verbs_are_skipped(self):
        words = words_from("organizing itineraries, planning museums, booking concerts.")
        labels = [i["label"] for i in board.detect_checklist(words)[0]["items"]]
        self.assertEqual(labels, ["itineraries", "museums", "concerts"])

    def test_missing_full_stop_does_not_swallow_the_next_sentence(self):
        words = words_from("Mi kit es un trípode, un micrófono, una lámpara y una libreta "
                           "Después todo va a Google Drive Nos vemos la próxima semana")
        runs = board.detect_checklist(words, language="es")
        self.assertEqual([i["label"] for i in runs[0]["items"]],
                         ["trípode", "micrófono", "lámpara", "libreta"])

    def test_spanish_list(self):
        words = words_from("Lo que hice fue organizar itinerarios, organizar museos, conciertos.")
        runs = board.detect_checklist(words, language="es")
        self.assertEqual([i["label"] for i in runs[0]["items"]],
                         ["itinerarios", "museos", "conciertos"])

    def test_spanish_last_item_after_y(self):
        words = words_from("Mi kit es un trípode, un micrófono, una lámpara y una libreta.")
        runs = board.detect_checklist(words, language="es")
        self.assertEqual([i["label"] for i in runs[0]["items"]],
                         ["trípode", "micrófono", "lámpara", "libreta"])

    def test_needs_punctuation(self):
        words = words_from("a tripod a microphone a softbox and a notebook")
        self.assertEqual(board.detect_checklist(words), [])


class Mentions(unittest.TestCase):
    def test_named_tool_gets_a_tag_on_its_word(self):
        cards = [card("I keep it in Notion", 2.0)]
        tags = board.pick_mentions(cards, cap.DEFAULT_TOOLS)
        self.assertEqual(len(tags), 1)
        self.assertEqual(tags[0]["label"], "Notion")
        self.assertEqual(tags[0]["at"], cards[0]["words"][4]["start"])

    def test_longest_name_wins(self):
        cards = [card("Save it to Google Drive", 0)]
        tags = board.pick_mentions(cards, cap.DEFAULT_TOOLS + ("Google",))
        self.assertEqual(tags[0]["label"], "Google Drive")

    def test_a_repeated_name_shows_once(self):
        cards = [card("Notion is great", 0), card("I love Notion", 5)]
        self.assertEqual(len(board.pick_mentions(cards, cap.DEFAULT_TOOLS)), 1)

    def test_tags_never_overlap(self):
        cards = [card("Notion Figma Canva", 0, step=0.2)]
        tags = board.pick_mentions(cards, cap.DEFAULT_TOOLS)
        for a, b in zip(tags, tags[1:]):
            self.assertLessEqual(a["until"], b["at"])

    def test_extra_terms_and_feature_lines(self):
        cards = [card("Ask Sparrow first", 0)]
        tags = board.pick_mentions(cards, ("Sparrow",), {"sparrow": "Your helper"})
        self.assertEqual(tags[0]["feature"], "Your helper")

    def test_excluded_terms_are_skipped(self):
        cards = [card("I keep it in Notion", 0)]
        self.assertEqual(board.pick_mentions(cards, cap.DEFAULT_TOOLS, exclude=("notion",)), [])


class HookAndClosing(unittest.TestCase):
    def test_hook_ends_just_after_first_card(self):
        cards = [card("Here is my week", 0.0)]
        start, end = board.hook_timing(cards)
        self.assertEqual(start, 0.06)
        self.assertAlmostEqual(end, cards[0]["end"] + 0.16)

    def test_hook_is_capped(self):
        cards = [card("this first card is quite long", 0.0, step=0.5)]
        self.assertEqual(board.hook_timing(cards)[1], 1.6)

    def test_closing_enters_before_a_one_word_goodbye(self):
        cards = [card("See you next week", 10.0), card("Bye", 12.0)]
        self.assertAlmostEqual(board.closing_start(cards, 13.0), 11.7)

    def test_closing_default_is_last_half_second(self):
        cards = [card("See you next week", 10.0)]
        self.assertAlmostEqual(board.closing_start(cards, 12.0), 11.54)


class Build(unittest.TestCase):
    def setUp(self):
        text = ("Here's how I make a week of videos. Use Notion to plan. "
                "Use Figma to design. Use CapCut to edit. "
                "My kit is a tripod, a microphone, a softbox and a notebook. "
                "Then everything goes to Google Drive. See you next week. Bye!")
        self.words = words_from(text)
        self.cards = cap.chunk_cards(self.words)
        dur = self.words[-1]["end"] + 0.5
        self.bd = board.build(self.cards, duration=dur, words=self.words,
                              name="Your Name", handle="@yourhandle")

    def test_every_lane_appears(self):
        bd = self.bd
        self.assertEqual(bd["hook"]["text"], "3 things I want to show you")
        self.assertEqual([i["label"] for i in bd["toolbox"]["items"]],
                         ["Notion", "Figma", "CapCut"])
        self.assertEqual(len(bd["checklists"]), 1)
        self.assertEqual([m["label"] for m in bd["mentions"]], ["Google Drive"])
        self.assertIsNotNone(bd["closing"])
        self.assertIsNotNone(bd["payoff"])

    def test_top_band_items_never_overlap(self):
        bd = self.bd
        spans = [(bd["toolbox"]["start"], bd["toolbox"]["end"])]
        spans += [(r["start"], r["end"]) for r in bd["checklists"]]
        spans += [(m["at"], m["until"]) for m in bd["mentions"]]
        spans += [(bd["closing"]["start"], bd["closing"]["end"])]
        spans.sort()
        for a, b in zip(spans, spans[1:]):
            self.assertLessEqual(a[1], b[0])

    def test_list_right_after_toolbox_keeps_its_first_item(self):
        words = words_from("Use Notion to plan. Use Figma to design. Use CapCut to edit. "
                           "My kit is a tripod, a microphone, a softbox and a notebook.",
                           pause=0.2)
        cards = cap.chunk_cards(words)
        bd = board.build(cards, duration=words[-1]["end"] + 1, words=words)
        self.assertIsNotNone(bd["toolbox"])
        self.assertEqual(bd["checklists"][0]["items"][0]["label"], "tripod")
        self.assertLessEqual(bd["checklists"][0]["start"], bd["checklists"][0]["items"][0]["at"])

    def test_captions_never_overlap(self):
        caps = self.bd["captions"]
        for a, b in zip(caps, caps[1:]):
            self.assertLess(a["show_until"], b["start"])

    def test_toolbox_cards_leave_the_caption_lane(self):
        shown = {c["text"] for c in self.bd["captions"]}
        self.assertNotIn("Use Notion to plan", shown)

    def test_lanes_turn_off(self):
        bd = board.build(self.cards, duration=30, words=self.words, hook=False,
                         toolbox=False, checklist=False, mentions=False, closing=False,
                         highlight=False)
        self.assertIsNone(bd["hook"])
        self.assertIsNone(bd["toolbox"])
        self.assertEqual(bd["checklists"], [])
        self.assertEqual(bd["mentions"], [])
        self.assertIsNone(bd["closing"])
        self.assertEqual(bd["emphasis"], [])
        self.assertIsNone(bd["payoff"])

    def test_without_a_list_the_hook_borrows_the_opening(self):
        words = words_from("Here's what I learned this year. It was a lot.")
        cards = cap.chunk_cards(words)
        bd = board.build(cards, duration=10, words=words)
        self.assertTrue(bd["hook"]["text"].startswith("Here's what I learned"))
        self.assertEqual(bd["hook"]["slots"], 0)

    def test_spanish_hook_count(self):
        words = words_from("Usa Notion para planear. Usa Figma para diseñar. Usa CapCut para editar.")
        cards = cap.chunk_cards(words, language="es")
        bd = board.build(cards, duration=10, words=words, language="es")
        self.assertEqual(bd["hook"]["text"], "3 cosas que quiero enseñarte")

    def test_no_name_no_closing(self):
        bd = board.build(self.cards, duration=30, words=self.words)
        self.assertIsNone(bd["closing"])


class Emphasis(unittest.TestCase):
    def test_tool_name_beats_long_word(self):
        cards = [card("absolutely wonderful Notion trick", 0)]
        e = board.pick_emphasis(cards, set(), TERMS, set(), min_len=8)
        self.assertEqual(e[0]["text"], "Notion")

    def test_highlights_are_spaced_out(self):
        cards = [card("an extraordinary moment", 0), card("another tremendous result", 1.5)]
        e = board.pick_emphasis(cards, set(), TERMS, set(), min_len=8)
        self.assertEqual(len(e), 1)


if __name__ == "__main__":
    unittest.main()
