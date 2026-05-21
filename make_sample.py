#!/usr/bin/env python3
"""Generate a small sample deck (with speaker notes) to try out pptx2video.

    python make_sample.py            # -> sample_deck.pptx
    python pptx2video.py sample_deck.pptx
"""

from pptx import Presentation

SLIDES = [
    ("pptx2video Demo", "A workflow that narrates slide decks",
     "Hello and welcome. This short demo shows how the pptx to video workflow "
     "turns a slide deck into a narrated video. Each slide you see is read "
     "aloud from its speaker notes."),
    ("How It Works", "Notes, slides, speech, video",
     "The workflow has four steps. First, it extracts the speaker notes from "
     "every slide. Second, it renders each slide to an image. Third, it "
     "synthesizes speech from the notes. Finally, it combines everything into "
     "one video file."),
    ("Thank You", "Questions welcome",
     "That is the end of the demo. Thank you for watching, and feel free to "
     "reach out with any questions."),
]


def main() -> None:
    prs = Presentation()
    for title, subtitle, note in SLIDES:
        slide = prs.slides.add_slide(prs.slide_layouts[1])  # title + content
        slide.shapes.title.text = title
        slide.placeholders[1].text = subtitle
        slide.notes_slide.notes_text_frame.text = note
    prs.save("sample_deck.pptx")
    print(f"wrote sample_deck.pptx with {len(SLIDES)} slides")


if __name__ == "__main__":
    main()
