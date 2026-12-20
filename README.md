[Español](README.es.md) · **English**

![Shorts Captions for Mac](assets/banner-en.gif)

# shorts-captions-mac

Turn a raw vertical video into a short with animated captions, on your own Mac, for free.

![A drawn presenter talks while captions, a toolbox card, a checklist, a tool tag and a closing card appear on beat](assets/demo.gif)

*The demo uses a drawn presenter and a computer voice reading an invented script. No real person or recording.*

## The problem it solves

You film a 60-second video, then spend an hour in an editor typing captions, sliding each one until it matches your voice, and adding the same title and name card you added last week. Caption apps do part of that, but they upload your audio and charge every month.

This does it in one command. It listens to the video on your Mac, writes the captions, and adds graphics only where what you said calls for them.

## How to install it

You need a Mac with Apple Silicon (M1 or newer) and [Homebrew](https://brew.sh) (a free installer for Mac tools). Open the Terminal app and run these three lines, one at a time:

1. `brew install ffmpeg python@3.12`
2. `git clone https://github.com/valalfuzzi/shorts-captions-mac && cd shorts-captions-mac`
3. `python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt`

**You'll know it worked when** `.venv/bin/python -m shorts_captions --help` prints the list of options.

## How to use it

```bash
.venv/bin/python -m shorts_captions ~/Desktop/my-video.mov --name "Your Name" --handle "@you"
```

The finished video lands next to the original as `my-video - short.mp4`. Run it again and you get `my-video - short v2.mp4`, so nothing is ever overwritten.

- The first run downloads the speech model once (about 1.6 GB). After that it works offline.
- Word-level timing is slow: plan on up to the video's own length (a 2-minute video can take up to 2 minutes to transcribe). The transcript is saved, so the next run on the same video skips straight to drawing.
- English and Spanish rules are built in, and the language is detected for you. Force one with `--language es`.
- To check the look before rendering, `--still 5` saves a PNG of second 5.

## What shows up on screen

Every graphic starts on the moment a word is spoken. If nothing you said calls for a graphic, it doesn't appear.

- **Captions:** 3 to 5 words per card, no punctuation, never split in the middle of a name or right after "the".
- **Highlighter:** at most one word per card, swept in just after you say it. Tool names come first, then long words. The last card gets swept whole.
- **Hook:** a title card in the first second. If you list things later, it promises the count ("3 things I want to show you"). If not, it uses your opening words.
- **Toolbox:** when several sentences in a row start the same way ("Use Notion to plan. Use Figma to design."), a card fills up, one row per item.
- **Includes list:** when you list things inside one sentence ("a tripod, a microphone and a notebook"), a checklist ticks along with you.
- **Tags:** a label pops up when you name a tool. Common ones are detected; add yours with `--mention "Sparrow"`, or with a line under it: `--mention "Sparrow=My booking app"`.
- **Closing card:** your name and handle, timed to land in the pause before your goodbye.

It also cuts the dead air before your first word (keeping a quarter second), gives your voice a gentle EQ and compression, and sets the loudness to -14 LUFS, the level TikTok, Reels and Shorts play at.

Graphics stay in the top band and captions in the lower band, clear of the buttons and text those apps draw over your video. If your face sits where the captions go, move them with `--caption-top 1300`, or film a step further back. Turn any of these off with `--no-hook`, `--no-toolbox`, `--no-checklist`, `--no-mentions`, `--no-closing` or `--no-highlight`.

## Make it yours

Copy `theme.json`, change what you like, and pass it with `--theme my-theme.json`. Anything you leave out keeps its default.

```json
{
  "highlight": "#00E0FF",
  "accent": "#FF5A36",
  "caption_style": "outline",
  "caption_uppercase": true
}
```

Keys: `font` and `font_secondary` (paths to .ttf files), `caption_size`, `caption_style` (`plate` or `outline`), `caption_uppercase`, `text`, `plate`, `highlight`, `accent`, `card`, `tag_colors`, `shadow`. The bundled font is Poppins, under the SIL Open Font License.

## It's safe because…

Everything runs on your Mac. Your video and audio are never uploaded; the only time it goes online is the one-time model download. It reads your video and writes a new file next to it. The original is never changed or deleted.

## What's next

Moving graphics off your face automatically, music under the voice, small sound effects on the beats, and joining a talking clip with a screen recording in one command.

<details>
<summary>Technical background</summary>

- **Stack:** Python 3.10+, [mlx-whisper](https://github.com/ml-explore/mlx-examples/tree/main/whisper) with `whisper-large-v3-turbo`, Pillow, ffmpeg.
- **How it works:**

  ```mermaid
  flowchart LR
    A[video] --> B[16 kHz audio, 10-min pieces]
    B --> C[mlx-whisper, word timestamps]
    C --> D[trim + caption cards]
    D --> E[motion board: lanes and timings]
    E --> F[Pillow: RGBA frames]
    F --> G[ffmpeg: overlay + voice EQ + loudnorm]
    A --> G
    G --> H[short.mp4]
  ```

  Transcripts are cached in `work/` by file fingerprint. Caption cards come from a small dynamic program: hard rules (never cross a pause of 0.32 s or a sentence end, at most 5 words and 3.2 s, never split a multi-word tool name, never two tools on one card) plus costs for card size, ending on a function word, and a new clause starting mid-card. The board decides each lane from the words alone. Lanes that share the top band wait for each other. Frames are drawn from cached sprites, unchanged frames are reused, and raw RGBA goes to ffmpeg over a pipe, so there's no intermediate video file.
- **Why Pillow and not a browser renderer:** it needs nothing beyond Python and ffmpeg, works with any ffmpeg build (no libass needed), and avoids alpha-channel video files entirely.
- **What's inside:** `shorts_captions/` (the tool: `transcribe.py`, `captions.py`, `board.py`, `render.py`, `media.py`, `safe_zones.py`, `theme.py`, `lang.py`), `theme.json` (default look), `fonts/` (Poppins + its license), `demo/make_demo_clip.py` (builds the synthetic demo clip with Pillow and macOS `say`), `tests/`.
- **Limitations:** made for vertical video (anything else is center-cropped to 9:16). The includes list depends on Whisper writing commas. Word lists exist for English and Spanish; other languages use the English rules. Graphic positions are fixed bands, not face-aware. One speaker.
- **Tests:** `.venv/bin/python -m unittest discover -s tests` (no network, no model).

</details>

## Questions

Shared as-is: open an issue and I'll look when I can. MIT license.

## More tools like this

I publish free tools like this one in my newsletter, [Val en Nerd Heart](https://valatnerdheart.substack.com) (in Spanish).

## Who made it

Me, [Valeria Alfuzzi](https://www.valeriaalfuzzi.com), a Notion consultant and AI systems architect at [Nerd Heart](https://nerdheart.net). If you want something like this for your business, or have an idea to make it better, email me at [team@nerdheart.net](mailto:team@nerdheart.net) or visit [valeriaalfuzzi.com](https://www.valeriaalfuzzi.com).
