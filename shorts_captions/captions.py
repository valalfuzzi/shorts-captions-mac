"""Turn a word-level transcript into short caption cards.

Pure Python, no I/O, so every rule here has a unit test.

Two rules drive everything:

* A card never crosses a pause or a sentence ending. A card that spans one
  reads as two thoughts glued together.
* Splitting is a small dynamic program, not greedy. Greedy ends cards on
  "the" or "of" and splits names in half; the cost function rules those out.

A word is a dict: {"text": "Hello,", "start": 0.12, "end": 0.48}.
"""
from __future__ import annotations

import unicodedata

from . import lang as lang_mod

# Punctuation is stripped from captions on purpose: short captions read faster
# without it, and a trailing comma on a card that is about to vanish is noise.
_PUNCT = ",.;:!?¡¿…\"«»“”"
_SENTENCE_END = (".", "!", "?", "…")

# Tools people name on camera. Used for the highlighter, the mention tags and
# the toolbox labels. Add your own with --mention.
DEFAULT_TOOLS = (
    "Notion", "Figma", "Canva", "CapCut", "ChatGPT", "Claude", "Gemini",
    "Google Drive", "Google Docs", "Slack", "Trello", "Asana", "Zapier",
    "Airtable", "Obsidian", "Premiere", "DaVinci Resolve",
    "Final Cut", "Photoshop", "Lightroom", "Excel", "YouTube", "TikTok",
    "Instagram", "LinkedIn", "Substack", "GitHub", "Shopify", "Webflow",
)


def strip_punct(text: str) -> str:
    """Drop surrounding punctuation, keep accents and capitals."""
    return text.strip().strip(_PUNCT).strip()


def fold(text: str) -> str:
    """Accent- and case-insensitive key. For matching only, never for display."""
    s = unicodedata.normalize("NFKD", text)
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def folded(words) -> set[str]:
    return {fold(w) for w in words}


def ends_sentence(text: str) -> bool:
    return text.rstrip().endswith(_SENTENCE_END)


def split_phrases(words: list[dict], gap: float = 0.32) -> list[list[dict]]:
    """Hard boundaries: a real pause or a sentence ending."""
    groups: list[list[dict]] = []
    cur: list[dict] = []
    for i, w in enumerate(words):
        cur.append(w)
        next_gap = (words[i + 1]["start"] - w["end"]) if i + 1 < len(words) else 0.0
        if ends_sentence(w["text"]) or next_gap >= gap:
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    return groups


def _protected_spans(texts: list[str], protected) -> list[tuple[int, int]]:
    """Index ranges a card boundary must not fall inside (multi-word names)."""
    keys = [fold(strip_punct(t)) for t in texts]
    spans = []
    for phrase in protected:
        parts = fold(phrase).split()
        n = len(parts)
        if n < 2:
            continue
        for i in range(len(keys) - n + 1):
            if keys[i:i + n] == parts:
                spans.append((i, i + n))
    return spans


def _card_cost(group, i, j, *, target, min_words, max_words, max_card_s,
               min_card_s, terms, spans, function_words, clause_leads):
    n = j - i
    if n > max_words:
        return None
    dur = group[j - 1]["end"] - group[i]["start"]
    if dur > max_card_s:
        return None
    for a, b in spans:
        if a < j < b:
            return None
    # Two named tools on one card hide the 1-2-3: each needs its own beat.
    hits = sum(1 for k in range(i, j) if fold(strip_punct(group[k]["text"])) in terms)
    if hits >= 2:
        return None

    cost = float((n - target) ** 2)
    if j < len(group) and fold(strip_punct(group[j - 1]["text"])) in function_words:
        cost += 12.0
    for k in range(i + 1, j):
        if fold(strip_punct(group[k]["text"])) in clause_leads:
            cost += 8.0
    if n < min_words:
        cost += 14.0 * (min_words - n)
    if dur < min_card_s:
        cost += 6.0
    if group[j - 1]["text"].rstrip().endswith(","):
        cost -= 1.5
    if j < len(group) and group[j]["start"] - group[j - 1]["end"] >= 0.12:
        cost -= 1.0
    return cost


def chunk_cards(words, *, min_words=3, target=4, max_words=5, max_card_s=3.2,
                min_card_s=0.45, terms=DEFAULT_TOOLS, language="en"):
    """Split words into caption cards of 3-5 words, without punctuation.

    Returns [{"text", "start", "end", "words": [...]}, ...]. Each card keeps
    its words (punctuation stripped) with their real timestamps.
    """
    pack = lang_mod.get(language)
    terms_f = folded(terms)
    fw, cl = folded(pack["function_words"]), folded(pack["clause_leads"])
    cards: list[dict] = []

    for group in split_phrases(words):
        spans = _protected_spans([w["text"] for w in group], terms)
        n = len(group)
        best: list[tuple[float, int] | None] = [None] * (n + 1)
        best[0] = (0.0, -1)
        for j in range(1, n + 1):
            for i in range(max(0, j - max_words), j):
                if best[i] is None:
                    continue
                c = _card_cost(group, i, j, target=target, min_words=min_words,
                               max_words=max_words, max_card_s=max_card_s,
                               min_card_s=min_card_s, terms=terms_f, spans=spans,
                               function_words=fw, clause_leads=cl)
                if c is None:
                    continue
                total = best[i][0] + c
                if best[j] is None or total < best[j][0]:
                    best[j] = (total, i)
        if best[n] is None:      # nothing met the hard rules: fixed-size fallback
            splits = list(range(0, n, max_words)) + [n]
        else:
            splits, j = [n], n
            while j > 0:
                j = best[j][1]
                splits.append(j)
            splits.reverse()

        for a, b in zip(splits, splits[1:]):
            chunk = group[a:b]
            kept = [w for w in chunk if strip_punct(w["text"])]
            if not kept:
                continue
            text = " ".join(strip_punct(w["text"]) for w in kept)
            text = text[0].upper() + text[1:]
            cards.append({
                "text": text,
                "start": round(kept[0]["start"], 3),
                "end": round(kept[-1]["end"], 3),
                "words": [{"text": strip_punct(w["text"]),
                           "start": round(w["start"], 3),
                           "end": round(w["end"], 3)} for w in kept],
            })
    return cards


def shift_words(words: list[dict], offset: float) -> list[dict]:
    """Move words onto the trimmed timeline. Words cut by the trim are dropped."""
    out = []
    for w in words:
        if w["start"] >= offset - 1e-6:
            out.append({**w, "start": round(w["start"] - offset, 3),
                        "end": round(w["end"] - offset, 3)})
    return out
