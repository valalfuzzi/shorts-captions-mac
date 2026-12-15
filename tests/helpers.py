"""Build fake transcripts for tests. Invented text, no audio, no model."""


def words_from(text, start=0.0, step=0.3, pause=0.5):
    """Each word lasts `step` seconds; a sentence end adds a `pause`."""
    out, t = [], start
    for tok in text.split():
        out.append({"text": tok, "start": round(t, 3), "end": round(t + step - 0.05, 3)})
        t += step
        if tok.endswith((".", "!", "?")):
            t += pause
    return out
