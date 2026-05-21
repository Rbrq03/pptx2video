# pptx2video

Turn a **PowerPoint deck with speaker notes** into a **narrated video**.
Each slide is shown while an AI voice reads that slide's speaker notes.

## How it works

1. **Speaker notes** are extracted from the `.pptx` (`python-pptx`).
2. Each **slide is rendered to an image** — LibreOffice converts the deck to a
   PDF, then PyMuPDF rasterizes every page.
3. The notes are **synthesized to speech** with `edge-tts` (Microsoft Edge's
   free online TTS — no API key needed).
4. `ffmpeg` muxes each slide image with its audio and **concatenates** all
   clips into one MP4.

A slide with no speaker notes becomes a short silent clip (3 s by default).

## Requirements

System tools (install once):

```bash
brew install ffmpeg
brew install --cask libreoffice
```

Python packages:

```bash
pip install -r requirements.txt
```

## Quick start

```bash
python make_sample.py             # generates sample_deck.pptx (3 slides)
python pptx2video.py sample_deck.pptx
```

## Usage

```bash
python pptx2video.py deck.pptx                      # -> deck.mp4
python pptx2video.py deck.pptx -o talk.mp4
python pptx2video.py deck.pptx --voice en-US-GuyNeural
python pptx2video.py deck.pptx --rate +30%          # speak 30% faster
python pptx2video.py deck.pptx --width 1280 --height 720 --fps 24
python pptx2video.py deck.pptx --keep-temp          # keep intermediate files
```

List available voices:

```bash
edge-tts --list-voices
```

Common English voices: `en-US-AriaNeural`, `en-US-GuyNeural`,
`en-US-JennyNeural`, `en-GB-SoniaNeural`.

## Options

| Flag | Default | Meaning |
|------|---------|---------|
| `-o, --output` | `<pptx>.mp4` | output video path |
| `--voice` | `en-US-AriaNeural` | edge-tts voice |
| `--rate` | `+0%` | speech rate, e.g. `+30%` faster or `-10%` slower |
| `--width` / `--height` | `1920` / `1080` | output resolution |
| `--fps` | `30` | output frame rate |
| `--keep-temp` | off | keep the temp working directory |

## Notes & limitations

- Slides are static images — animations/transitions are not preserved.
- Rendering fidelity depends on LibreOffice; fonts missing on the system may
  be substituted.
- `edge-tts` needs an internet connection.
