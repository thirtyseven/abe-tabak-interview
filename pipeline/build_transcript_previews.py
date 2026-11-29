"""Build browser-readable draft transcript pages for Tapes 3–9."""

import hashlib
import html
import json
from pathlib import Path

from build_reader import inline_text, timestamp


ROOT = Path(__file__).resolve().parents[1]
CSS = ROOT / "tapes" / "assets" / "transcript-preview.css"


def esc(value):
    return html.escape(str(value), quote=True)


def build(number):
    collection = json.loads((ROOT / "site" / "collection.json").read_text())
    if number not in collection["upcoming"]["numbers"]:
        raise ValueError(f"Tape {number} has a published audio reader; refusing to replace it with a transcript preview")
    transcript = json.loads((ROOT / "transcripts" / f"tape-{number}.json").read_text())
    rows = transcript["segments"]
    if not rows:
        raise ValueError(f"Tape {number} has no transcript passages")
    duration = timestamp(max(row["end"] for row in rows))
    css_url = "../assets/transcript-preview.css?v=" + hashlib.sha256(CSS.read_bytes()).hexdigest()[:12]
    nav = []
    for other in range(1, 10):
        if other == number:
            nav.append(f'<strong aria-current="page">{other}</strong>')
        else:
            nav.append(f'<a href="../tape-{other}/">{other}</a>')
    passages = []
    current_block = None
    for row in rows:
        start = float(row["start"])
        block = int(start // 600)
        if block != current_block:
            if current_block is not None:
                passages.append("</section>\n")
            current_block = block
            block_start = block * 600
            passages.append(
                f'<section class="time-block" id="minute-{block_start}">'
                f'<h2>{timestamp(block_start)} onward</h2>\n'
            )
        review = '<span class="review">Check audio</span>' if row.get("needs_review") else ""
        passages.append(
            f'<div class="turn" id="at-{int(round(start * 1000))}">'
            f'<time datetime="PT{int(start)}S">{timestamp(start)}</time>'
            f'<div><p class="speaker">{esc(row.get("speaker") or "Unclear speaker")}{review}</p>'
            f'<p class="speech">{inline_text(row["text"])}</p></div></div>\n'
        )
    passages.append("</section>\n")
    page = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="Working transcript draft for Abe Tabak Tape {number}.">
  <title>Abe Tabak tapes · Tape {number} transcript</title>
  <link rel="stylesheet" href="{esc(css_url)}">
</head>
<body>
  <a class="skip" href="#transcript">Skip to transcript</a>
  <header class="masthead"><a href="../../">← The Tabak archive</a><span>FAMILY ORAL HISTORY</span></header>
  <main>
    <div class="intro">
      <p class="eyebrow">WORKING TRANSCRIPT · TAPE {number:02}</p>
      <h1>Tape {number}</h1>
      <p class="lede">Abe Tabak and family · approximately {duration}</p>
      <p>This is an automatic transcript with context corrections, prepared for family review. Speaker names and uncertain words still need listening checks. Non-English terms shown in italics are preserved as transcribed.</p>
      <p class="notice">The recording is not yet available in this browser reader.</p>
      <p><a class="download" href="transcript-draft.txt">Open the plain-text draft ↗</a></p>
    </div>
    <nav class="tape-nav" aria-label="Browse the nine tapes"><span>Tapes</span>{''.join(nav)}</nav>
    <div class="transcript" id="transcript">\n{''.join(passages)}    </div>
    <p class="end">End of Tape {number} · <a href="../../">Back to the collection</a></p>
  </main>
</body>
</html>
"""
    output = ROOT / "tapes" / f"tape-{number}" / "index.html"
    output.write_text(page)
    print(f"Wrote {output} ({len(rows)} passages)")


if __name__ == "__main__":
    collection = json.loads((ROOT / "site" / "collection.json").read_text())
    for tape in collection["upcoming"]["numbers"]:
        build(tape)
