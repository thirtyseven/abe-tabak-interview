"""Build a static reader from a recording config and canonical transcript.

Usage: python3 pipeline/build_reader.py recordings/tape-1.json
       python3 pipeline/build_reader.py pipeline/fixtures/recording.json --output work/reader-fixture/index.html
"""

import argparse
import hashlib
import html
import json
import os
import re
from pathlib import Path
from string import Template

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "tapes" / "assets"


def timestamp(value):
    value = int(value)
    return f"{value // 3600:02}:{value // 60 % 60:02}:{value % 60:02}"


def escaped(value):
    return html.escape(str(value), quote=True)


def inline_text(value):
    """Render the correction editor's existing *term* convention."""
    parts = escaped(value).split("*")
    return "".join(f"<em>{part}</em>" if index % 2 else part for index, part in enumerate(parts))


def render_rows(rows, chapters):
    article = []
    current = None
    for row in rows:
        start = float(row["start"])
        chapter = max((index for index, item in enumerate(chapters) if item["start"] <= start), default=0)
        if chapter != current:
            if current is not None:
                article.append("</section>")
            current = chapter
            heading = chapters[chapter]
            article.append(
                f'<section class="chapter" id="chapter-{chapter}"><h2><small>{timestamp(heading["start"])}</small>{escaped(heading["title"])}</h2>'
            )
        review = " review" if row.get("needs_review") else ""
        badge = '<span class="badge">Check audio</span>' if row.get("needs_review") else ""
        speaker = escaped(row.get("speaker") or "Unclear speaker")
        family_note = str(row.get("family_note") or "").strip()
        note = f'<span class="editorial-note">Family note: {escaped(family_note)}</span>' if family_note else ""
        article.append(
            f'<div class="utterance{review}" data-key="{start:.3f}" data-start="{start}" data-end="{float(row["end"])}">'
            f'<button class="stamp" data-seek="{start}">{timestamp(start)}</button>'
            f'<div class="utterance-main"><p>{badge}<strong class="speaker">{speaker}:</strong> '
            f'<span class="transcript-text" data-markdown="{escaped(row["text"])}">{inline_text(row["text"])}</span>{note}</p>'
            '<button class="edit-toggle" type="button">Correct or annotate</button></div></div>'
        )
    if current is not None:
        article.append("</section>")
    return "".join(article)


def build(config_path, output_override=None, preview=False):
    config_path = config_path.resolve()
    config = json.loads(config_path.read_text())
    for field in ("title", "eyebrow", "heading", "description", "notice", "media_title", "media_id", "speakers", "chapters", "annotations", "storage_key", "player_size_key", "export_recording", "export_filename", "transcript"):
        if field not in config:
            raise ValueError(f"Missing recording configuration: {field}")
    if not isinstance(config["media_id"], str) or not re.fullmatch(r"[A-Za-z0-9_-]{11}", config["media_id"]):
        raise ValueError("Reader needs a published YouTube media ID before it can be built")
    transcript_path = (config_path.parent / config["transcript"]).resolve()
    transcript = json.loads(transcript_path.read_text())
    rows = transcript["segments"]
    if not rows or not config["chapters"] or config["chapters"][0]["start"] != 0:
        raise ValueError("Reader needs transcript passages and chapters beginning at zero")
    if output_override:
        output = Path(output_override).resolve()
    elif config.get("output"):
        output = (config_path.parent / config["output"]).resolve()
    else:
        raise ValueError("Pass --output or set output in recording configuration")
    if preview and (not output_override or output == ROOT / "index.html" or ROOT / "tapes" in output.parents):
        raise ValueError("Preview output must be an explicit path outside the published site")
    output.parent.mkdir(parents=True, exist_ok=True)
    collection = json.loads((ROOT / "site" / "collection.json").read_text())
    published = []
    for record in collection["featured"]:
        if record.get("art") != "audio":
            continue
        candidate_config = (ROOT / record["recording_config"]).resolve()
        candidate = json.loads(candidate_config.read_text())
        candidate_output = (candidate_config.parent / candidate["output"]).resolve()
        if candidate_output.is_file():
            published.append((int(record["number"]), candidate_output))
    published.sort()
    current_number = next((number for number, page_path in published if page_path == output), None)
    if current_number is None and not preview:
        raise ValueError("Reader config is not listed as a published tape in site/collection.json")
    current_index = next((index for index, (number, _) in enumerate(published) if number == current_number), None)
    collection_nav = [f'<a href="{escaped(Path(os.path.relpath(ROOT / "index.html", output.parent)).as_posix())}">All tapes</a>']
    if current_index is not None and current_index:
        number, page_path = published[current_index - 1]
        href = Path(os.path.relpath(page_path.parent / "index.html", output.parent)).as_posix()
        collection_nav.append(f'<a rel="prev" href="{escaped(href)}">← Tape {number}</a>')
    if current_index is not None and current_index + 1 < len(published):
        number, page_path = published[current_index + 1]
        href = Path(os.path.relpath(page_path.parent / "index.html", output.parent)).as_posix()
        collection_nav.append(f'<a rel="next" href="{escaped(href)}">Tape {number} →</a>')
    asset_base = Path(os.path.relpath(ASSETS, output.parent)).as_posix()
    reader_js = ASSETS / "reader.js"
    reader_css = ASSETS / "reader.css"
    js_url = asset_base + "/reader.js?v=" + hashlib.sha256(reader_js.read_bytes()).hexdigest()[:12]
    css_url = asset_base + "/reader.css?v=" + hashlib.sha256(reader_css.read_bytes()).hexdigest()[:12]
    nav = "".join(
        f'<a href="#chapter-{index}" data-seek="{item["start"]}"><time>{timestamp(item["start"])}</time>{escaped(item["title"])}</a>'
        for index, item in enumerate(config["chapters"])
    )
    notes = "".join(f'<h3>{escaped(item["title"])}</h3><p>{escaped(item["text"])}</p>' for item in config["annotations"])
    runtime = {key: config[key] for key in ("media_id", "speakers", "storage_key", "player_size_key", "export_recording", "export_filename")}
    # Escape '<' so config text cannot terminate the JSON script element.
    runtime_json = json.dumps(runtime, ensure_ascii=False).replace("<", "\\u003c")
    page = Template((Path(__file__).parent / "reader_template.html").read_text()).substitute(
        title=escaped(config["title"]), eyebrow=escaped(config["eyebrow"]), heading=escaped(config["heading"]),
        description=escaped(config["description"]), notice=escaped(config["notice"]),
        media_title=escaped(config["media_title"]), media_id=escaped(config["media_id"]),
        css=escaped(css_url), js=escaped(js_url),
        nav=nav, collection_nav="<span>Browse collection:</span> " + " · ".join(collection_nav),
        rows=render_rows(rows, config["chapters"]), notes=notes, runtime_json=runtime_json,
    )
    output.write_text(page)
    print(f"Wrote {output} ({len(rows)} passages)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path, nargs="?", default=ROOT / "recordings" / "tape-1.json")
    parser.add_argument("--output", type=Path, help="Override the configured output path")
    parser.add_argument("--preview", action="store_true", help="Render an unpublished config to an explicit local output path")
    args = parser.parse_args()
    build(args.config, args.output, args.preview)
