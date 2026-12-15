"""Small word lists per language.

The caption and list detectors don't use a grammar tagger. They lean on a few
word lists instead, and those lists depend on the language. English and
Spanish ship here; add another language by copying one of these dicts.
"""
from __future__ import annotations

EN = {
    "code": "en",
    # Ending a card on one of these leaves the reader hanging mid-thought.
    "function_words": {
        "a", "an", "the", "and", "or", "but", "nor", "so", "to", "of", "in",
        "on", "at", "by", "for", "from", "with", "into", "onto", "over",
        "under", "about", "as", "than", "that", "which", "who", "whose",
        "when", "where", "while", "if", "because", "since", "until", "my",
        "your", "his", "her", "its", "our", "their", "this", "these", "those",
        "is", "are", "was", "were", "be", "been", "am", "i", "you", "we",
        "they", "it", "he", "she", "can", "will", "would", "should", "could",
        "do", "does", "did", "have", "has", "had", "very", "more", "most",
        "every", "each", "some", "any", "no", "not", "just", "how", "what",
        "really", "first", "next", "new", "best", "good", "big", "other",
    },
    # A new clause starting mid-card reads as a run-on.
    "clause_leads": {"how", "when", "where", "because", "but", "although",
                     "while", "which"},
    # A card opening with one of these is grammar, never a list item.
    "leads": {"how", "when", "where", "because", "but", "although", "that",
              "and", "so", "it", "this", "the", "a", "is", "then", "i", "you"},
    # Long words that carry no emphasis.
    "dull": {
        "basically", "practically", "absolutely", "literally", "obviously",
        "actually", "totally", "honestly", "seriously", "definitely",
        "something", "everything", "anything", "everyone", "someone",
        "probably", "different", "important", "because", "together",
        "yourself", "myself", "whatever", "through",
        "really", "simple", "things", "thing", "people", "little", "should",
        "includes", "include", "including",
    },
    # Cheap verb detector: "-ing" and "-ed" words are usually not list items.
    "verb_tails": ("ing", "ed", "ize", "ise"),
    # The last item of a spoken list usually hides behind one of these.
    "conjunctions": {"and", "or"},
    # Shortest word the highlighter will pick when no tool is named.
    "emphasis_min": 8,
    "hook_count": "{n} things I want to show you",
    "toolbox_title": "Toolbox",
    "checklist_title": "What's included",
}

ES = {
    "code": "es",
    "function_words": {
        "a", "al", "ante", "bajo", "con", "contra", "de", "del", "desde",
        "durante", "en", "entre", "hacia", "hasta", "para", "por", "según",
        "sin", "sobre", "tras", "y", "e", "o", "u", "ni", "que", "como",
        "cuando", "donde", "si", "pero", "aunque", "porque", "el", "la", "los",
        "las", "lo", "un", "una", "unos", "unas", "mi", "mis", "tu", "tus",
        "su", "sus", "me", "te", "se", "le", "les", "nos", "es", "muy", "mas",
        "este", "esta", "estos", "estas", "ese", "esa", "todo", "toda",
        "poder", "estoy", "estan", "estamos", "puedo", "puede", "pueden",
        "quiero", "quiere", "quieren", "voy", "va", "van", "he", "ha", "han",
        "ser", "estar", "primer", "primera", "gran", "buen", "buena", "nuevo",
        "nueva", "mejor", "peor", "otro", "otra", "otros", "otras", "mucho",
        "mucha", "muchos", "muchas", "cada",
    },
    "clause_leads": {"como", "cuando", "donde", "porque", "pero", "aunque"},
    "leads": {"como", "cuando", "donde", "porque", "pero", "aunque", "que", "y",
              "se", "lo", "la", "el", "es", "esto", "eso", "asi"},
    "dull": {
        "basicamente", "practicamente", "absolutamente", "literalmente",
        "obviamente", "realmente", "totalmente", "simplemente", "exactamente",
        "entonces", "tambien", "porque", "haciendo", "facilmente", "muchas",
        "cosas", "respecto", "mostrarles", "ensenarles", "utilizar", "incluye",
    },
    # Spanish verb endings: picks "museos" over "organizar".
    "verb_tails": ("ar", "er", "ir", "ando", "endo", "arse", "erse", "irse",
                   "an", "en", "aba", "ia", "ado", "ada", "aron", "ieron",
                   "amos", "emos", "imos"),
    "conjunctions": {"y", "e", "o", "u"},
    "emphasis_min": 10,
    "hook_count": "{n} cosas que quiero enseñarte",
    "toolbox_title": "Caja de herramientas",
    "checklist_title": "Lo que incluye",
}

PACKS = {"en": EN, "es": ES}


def get(code: str | None) -> dict:
    """The pack for a language code like 'en', 'es' or 'es-MX'. English if unknown."""
    key = (code or "en").lower().split("-")[0].split("_")[0]
    return PACKS.get(key, EN)
