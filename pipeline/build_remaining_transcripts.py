"""Align private Whisper drafts to Pyannote turns and export review copies."""

import argparse
import json
import re
import subprocess
from pathlib import Path

from align_diarization import align_segment


def norm(text):
    return re.sub(r"[^a-z0-9']+", " ", text.lower()).strip()


def secstamp(value):
    value = max(0, int(value))
    return f"{value // 3600:02}:{value // 60 % 60:02}:{value % 60:02}"


def repetitive_phrase(text):
    words = norm(text).split()
    if len(words) < 9:
        return False
    for width in range(3, min(8, len(words) // 2 + 1)):
        counts = {}
        for i in range(len(words) - width + 1):
            phrase = tuple(words[i:i + width])
            counts[phrase] = counts.get(phrase, 0) + 1
        if any(count >= 3 for count in counts.values()):
            return True
    return False


def source_duration(path):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        check=True, capture_output=True, text=True,
    )
    return round(float(result.stdout.strip()), 3)


def make_rows(raw, diarization):
    names = {cluster: f"Unidentified speaker {i + 1}"
             for i, cluster in enumerate(diarization["speakers"])}
    rows = []
    for segment in raw["segments"]:
        if not segment["text"].strip():
            continue
        speaker, speaker_confidence = align_segment(segment, diarization["turns"], names)
        text = segment["text"].strip()
        reasons = []
        compression = float(segment.get("compression_ratio", 0.0) or 0.0)
        logprob = segment.get("avg_logprob")
        if compression >= 4.0 and len(norm(text).split()) >= 5:
            reasons.append("high_compression")
        if repetitive_phrase(text):
            reasons.append("repetitive_text")
            reasons.append("probable_asr_repetition")
            text = "[Automatic transcript unreliable; check audio.]"
        if logprob is not None and float(logprob) < -0.8:
            reasons.append("low_asr_confidence")
        if speaker.startswith("Unidentified") or speaker in {"Multiple speakers", "Unclear speaker"}:
            reasons.append("speaker_unidentified")
        rows.append({
            "start": float(segment["start"]), "end": float(segment["end"]),
            "text": text, "speaker": speaker, "source_track": raw["track_id"],
            "source_start": float(segment["start"]), "confidence": logprob,
            "asr_compression_ratio": compression,
            "needs_review": bool(reasons), "speaker_confidence": round(speaker_confidence, 4),
            "review_reasons": reasons,
        })

    # Collapse high-confidence cases of decoder repetition. Keep ordinary short
    # acknowledgements and genuine repeated speech visible.
    grouped = []
    i = 0
    while i < len(rows):
        base = rows[i]
        key = norm(base["text"])
        group = [base]
        j = i + 1
        if key and len(key.split()) >= 2:
            while j < len(rows):
                candidate = rows[j]
                gap = candidate["start"] - group[-1]["end"]
                if (norm(candidate["text"]) == key and gap <= 8
                        and candidate["speaker"] == base["speaker"]):
                    group.append(candidate)
                    j += 1
                else:
                    break
        severe = any("high_compression" in row["review_reasons"]
                      or "repetitive_text" in row["review_reasons"]
                      or row["asr_compression_ratio"] >= 2.4 for row in group)
        if len(group) >= 3 or (len(group) >= 2 and severe):
            grouped.append({
                **base, "end": group[-1]["end"],
                "text": "[Automatic transcript unreliable; check audio.]",
                "needs_review": True,
                "review_reasons": sorted(set(base["review_reasons"] + ["probable_asr_repetition"])),
            })
            i = j
        else:
            grouped.append(base)
            i += 1

    # Remove short fragment echoes immediately repeated by the same speaker
    # when the next segment contains the fragment in full.
    deduped = []
    for row in grouped:
        if deduped:
            prev = deduped[-1]
            a, b = norm(prev["text"]), norm(row["text"])
            gap = row["start"] - prev["end"]
            same_phrase = a == b and len(a.split()) >= 2
            if (gap <= 1.0 and row["speaker"] == prev["speaker"]
                    and same_phrase
                    and ("high_compression" in row["review_reasons"]
                         or "high_compression" in prev["review_reasons"])):
                prev["end"] = row["end"]
                prev["needs_review"] = True
                prev["review_reasons"] = sorted(set(prev["review_reasons"] + ["probable_asr_repetition"]))
                continue
            if (gap <= 1.0 and row["speaker"] == prev["speaker"]
                    and min(len(a.split()), len(b.split())) <= 4
                    and (a.startswith(b + " ") or b.startswith(a + " "))):
                if len(a.split()) < len(b.split()):
                    deduped.pop()
                else:
                    continue
        deduped.append(row)
    return deduped


def text_export(number, source_name, model, rows):
    lines = [
        f"Abe Tabak tapes — Tape {number}",
        f"Automatic transcript draft · {model}",
        f"Source: {source_name}",
        "Speaker turns: Pyannote Community-1. Speaker names are unidentified pending family review.",
        "This draft has not been proofread against the audio. Repeated recognition failures are marked for review.",
        "",
    ]
    para = None
    for row in rows:
        rendered = row["text"]
        if (("probable_asr_repetition" in row["review_reasons"]
             or "repetitive_text" in row["review_reasons"]
             or "asr_end_exceeds_source" in row["review_reasons"])
                and not rendered.startswith("[Automatic transcript unreliable")):
            rendered += " [check audio]"
        if (para and row["speaker"] == para["speaker"]
                and row["start"] - para["end"] <= 2.0
                and len(para["text"]) + len(rendered) <= 500
                and row["end"] - para["start"] <= 90):
            para["text"] += " " + rendered
            para["end"] = row["end"]
        else:
            if para:
                lines.append(f"[{secstamp(para['start'])}] {para['speaker']}: {para['text']}")
            para = {"start": row["start"], "end": row["end"], "speaker": row["speaker"], "text": rendered}
    if para:
        lines.append(f"[{secstamp(para['start'])}] {para['speaker']}: {para['text']}")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_root", type=Path)
    parser.add_argument("asr_dir", type=Path)
    parser.add_argument("diarization_dir", type=Path)
    parser.add_argument("repo_root", type=Path)
    parser.add_argument("--only", type=int, choices=range(3, 10), help="build just one tape")
    args = parser.parse_args()

    numbers = [args.only] if args.only else range(3, 10)
    for number in numbers:
        raw_id = number + 5
        track_id = f"R{raw_id:02}"
        raw = json.loads((args.asr_dir / f"{track_id}.json").read_text())
        diarization = json.loads((args.diarization_dir / f"tape-{number}-diarization.json").read_text())
        sources = sorted((args.source_root / f"Abe Tabak {number}").glob("*.m4a"))
        if len(sources) != 1:
            raise ValueError(f"Expected one audio source for Tape {number}")
        duration = source_duration(sources[0])
        rows = make_rows({**raw, "track_id": track_id}, diarization)
        bounded_rows = []
        for row in rows:
            if row["start"] >= duration:
                continue
            if row["end"] > duration:
                row["end"] = duration
                row["needs_review"] = True
                row["review_reasons"] = sorted(set(row["review_reasons"] + ["asr_end_exceeds_source"]))
            bounded_rows.append(row)
        rows = bounded_rows
        model = "Whisper large-v3" if raw.get("model") == "mlx-community/whisper-large-v3-mlx" else "Whisper large-v3-turbo"
        transcript = {
            "title": f"Abe Tabak tapes — Tape {number}",
            "duration_seconds": duration,
            "sources": [{"track_number": 1, "track": sources[0].name, "start": 0.0,
                         "end": duration, "duration_seconds": duration}],
            "method": f"Automatic draft recognition using {model}. Obvious repetitive recognition failures are replaced with review markers.",
            "speaker_method": "Provisional Pyannote Community-1 speaker turns. Speaker clusters are left unidentified pending family review.",
            "segments": rows,
        }
        (args.repo_root / "transcripts" / f"tape-{number}.json").write_text(
            json.dumps(transcript, ensure_ascii=False, indent=2) + "\n"
        )
        folder = args.repo_root / "tapes" / f"tape-{number}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "transcript-draft.txt").write_text(
            text_export(number, sources[0].name, model, rows)
        )
        print(f"Tape {number}: {len(rows)} aligned passages, {len(diarization['speakers'])} clusters", flush=True)


if __name__ == "__main__":
    main()
