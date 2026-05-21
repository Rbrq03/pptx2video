#!/usr/bin/env python3
"""pptx2video — turn a PPTX (with speaker notes) into a narrated video.

Pipeline:
  1. Extract per-slide speaker notes        (python-pptx)
  2. Render each slide to a PNG image       (LibreOffice -> PDF -> PyMuPDF)
  3. Synthesize narration from the notes    (edge-tts)
  4. Mux each image + audio into a clip and concat them  (ffmpeg)

Usage:
  python pptx2video.py deck.pptx
  python pptx2video.py deck.pptx -o talk.mp4 --voice en-US-GuyNeural

List available voices:
  edge-tts --list-voices
"""

import argparse
import asyncio
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# --- defaults -------------------------------------------------------------
DEFAULT_VOICE = "en-US-AriaNeural"   # English voice (speaker notes are English)
DEFAULT_WIDTH = 1920
DEFAULT_HEIGHT = 1080
DEFAULT_FPS = 30
SLIDE_DPI = 150                      # rendering resolution for slide images
SILENT_SECONDS = 3.0                 # clip length for a slide with no notes


# --- tool discovery -------------------------------------------------------
def find_soffice() -> str:
    candidates = [
        "soffice",
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
        "/usr/local/bin/soffice",
        "/usr/bin/soffice",
    ]
    for c in candidates:
        found = shutil.which(c) or (c if os.path.exists(c) else None)
        if found:
            return found
    sys.exit("ERROR: LibreOffice (soffice) not found. Install: brew install --cask libreoffice")


def require_ffmpeg() -> str:
    ff = shutil.which("ffmpeg")
    if not ff:
        sys.exit("ERROR: ffmpeg not found. Install: brew install ffmpeg")
    return ff


# --- step 1: speaker notes ------------------------------------------------
def extract_notes(pptx_path: Path) -> list[str]:
    from pptx import Presentation

    prs = Presentation(str(pptx_path))
    notes = []
    for slide in prs.slides:
        text = ""
        if slide.has_notes_slide:
            tf = slide.notes_slide.notes_text_frame
            if tf is not None:
                text = tf.text or ""
        # collapse whitespace; keep paragraph breaks as spaces
        text = re.sub(r"\s+", " ", text).strip()
        notes.append(text)
    return notes


# --- step 2: render slides to images --------------------------------------
def render_slides(pptx_path: Path, workdir: Path, soffice: str) -> list[Path]:
    import fitz  # PyMuPDF

    fitz.TOOLS.mupdf_display_errors(False)  # silence harmless structure-tree warnings
    profile = (workdir / "lo_profile").as_uri()
    subprocess.run(
        [soffice, "-env:UserInstallation=" + profile, "--headless",
         "--convert-to", "pdf", "--outdir", str(workdir), str(pptx_path)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    pdf_path = workdir / (pptx_path.stem + ".pdf")
    if not pdf_path.exists():
        sys.exit(f"ERROR: LibreOffice did not produce {pdf_path}")

    images = []
    doc = fitz.open(str(pdf_path))
    for i, page in enumerate(doc):
        pix = page.get_pixmap(dpi=SLIDE_DPI)
        img_path = workdir / f"slide_{i:03d}.png"
        pix.save(str(img_path))
        images.append(img_path)
    doc.close()
    return images


# --- step 3: text to speech ----------------------------------------------
async def _synth(text: str, voice: str, rate: str, out_path: Path) -> None:
    import edge_tts

    communicate = edge_tts.Communicate(text, voice, rate=rate)
    await communicate.save(str(out_path))


def synth_narration(notes: list[str], voice: str, rate: str,
                    workdir: Path) -> list[Path | None]:
    audio_paths: list[Path | None] = []
    for i, text in enumerate(notes):
        if not text:
            print(f"  slide {i + 1}: no notes -> {SILENT_SECONDS:.0f}s silent clip")
            audio_paths.append(None)
            continue
        out = workdir / f"audio_{i:03d}.mp3"
        print(f"  slide {i + 1}: synthesizing {len(text)} chars")
        asyncio.run(_synth(text, voice, rate, out))
        audio_paths.append(out)
    return audio_paths


# --- step 4: build video --------------------------------------------------
def make_clip(ffmpeg: str, image: Path, audio: Path | None, out: Path,
              width: int, height: int, fps: int) -> None:
    scale = (f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
             f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,"
             f"fps={fps}")
    cmd = [ffmpeg, "-y"]
    if audio is not None:
        cmd += ["-loop", "1", "-i", str(image), "-i", str(audio)]
    else:
        cmd += ["-loop", "1", "-t", str(SILENT_SECONDS), "-i", str(image),
                "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
    cmd += [
        "-vf", scale,
        "-c:v", "libx264", "-tune", "stillimage", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
        "-shortest", str(out),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def concat_clips(ffmpeg: str, clips: list[Path], out: Path, workdir: Path) -> None:
    listfile = workdir / "concat.txt"
    listfile.write_text("".join(f"file '{c.resolve()}'\n" for c in clips))
    subprocess.run(
        [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(listfile),
         "-c", "copy", str(out)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


# --- main -----------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser(description="Turn a PPTX with speaker notes into a narrated video.")
    ap.add_argument("pptx", type=Path, help="input .pptx file")
    ap.add_argument("-o", "--output", type=Path, help="output .mp4 (default: <pptx name>.mp4)")
    ap.add_argument("--voice", default=DEFAULT_VOICE, help=f"edge-tts voice (default: {DEFAULT_VOICE})")
    ap.add_argument("--rate", default="+0%",
                    help="speech rate, e.g. +30%% (faster) or -10%% (slower); default +0%%")
    ap.add_argument("--width", type=int, default=DEFAULT_WIDTH)
    ap.add_argument("--height", type=int, default=DEFAULT_HEIGHT)
    ap.add_argument("--fps", type=int, default=DEFAULT_FPS)
    ap.add_argument("--keep-temp", action="store_true", help="keep the working directory")
    args = ap.parse_args()

    pptx_path = args.pptx.expanduser().resolve()
    if not pptx_path.is_file():
        sys.exit(f"ERROR: file not found: {pptx_path}")
    output = (args.output or pptx_path.with_suffix(".mp4")).expanduser().resolve()

    soffice = find_soffice()
    ffmpeg = require_ffmpeg()

    workdir = Path(tempfile.mkdtemp(prefix="pptx2video_"))
    try:
        print(f"[1/4] Extracting speaker notes from {pptx_path.name}")
        notes = extract_notes(pptx_path)
        print(f"      {len(notes)} slides")

        print("[2/4] Rendering slides to images (LibreOffice)")
        images = render_slides(pptx_path, workdir, soffice)
        if len(images) != len(notes):
            print(f"      WARNING: {len(images)} rendered pages vs {len(notes)} slides; "
                  "using the smaller count")
        n = min(len(images), len(notes))

        print(f"[3/4] Synthesizing narration (edge-tts, rate {args.rate})")
        rate = args.rate if args.rate.startswith(("+", "-")) else "+" + args.rate
        audios = synth_narration(notes[:n], args.voice, rate, workdir)

        print("[4/4] Building video (ffmpeg)")
        clips = []
        for i in range(n):
            clip = workdir / f"clip_{i:03d}.mp4"
            make_clip(ffmpeg, images[i], audios[i], clip, args.width, args.height, args.fps)
            clips.append(clip)
            print(f"      clip {i + 1}/{n} done")
        concat_clips(ffmpeg, clips, output, workdir)

        print(f"\nDone -> {output}")
    finally:
        if args.keep_temp:
            print(f"(temp kept: {workdir})")
        else:
            shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    main()
