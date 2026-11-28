"""Mark clearly identified Yiddish and Hebrew terms with Markdown italics.

Run after apply_contextual_corrections.py. This changes presentation only: it
retains the spelling already present in each transcript and does not resolve
uncertain ASR fragments or proper names.
"""

import json
import re
from pathlib import Path

from build_remaining_transcripts import text_export


ROOT = Path(__file__).resolve().parents[1]
TERMS = (
    "pidyon haben",
    "sheve bruchas",
    "sheva bruchas",
    "mazel tov",
    "machatunim",
    "beshmedrash",
    "besmedarish",
    "besmedrash",
    "mishpucha",
    "dukhenen",
    "kohanim",
    "kohen",
    "chuppah",
    "shabbos",
    "melamed",
    "tallis",
    "cheder",
    "kheyder",
    "dybbuk",
    "rebbe",
    "shonda",
    "shepsel",
    "treife",
    "mitzvah",
    "briss",
    "bris",
    "shul",
    "pidyon",  # In one Tape 5 passage, the phrase crosses a timestamp boundary.
    "haben",
)
PATTERN = re.compile(
    r"(?<!\w)(?:" + "|".join(re.escape(term) for term in TERMS) + r")(?!\w)",
    re.IGNORECASE,
)
MARKED = re.compile(r"(\*[^*]+\*)")


def mark_text(value, tape, start):
    # Keep existing family italics intact, including Tape 1's marked passages.
    pieces = MARKED.split(value)
    count = 0
    for index in range(0, len(pieces), 2):
        def mark(match):
            nonlocal count
            word = match.group(0)
            if tape == 8 and 2700 <= start < 2750 and word.lower() == "shul":
                return word  # Here the ASR reading may mean "show" in the Dybbuk story.
            if word.lower() == "mitzvah" and re.search(r"(?:bar\s+|bal-)\Z", match.string[:match.start()], re.I):
                return word  # Bar mitzvah is an established English expression.
            count += 1
            return f"*{word}*"

        pieces[index] = PATTERN.sub(mark, pieces[index])
        # In Tape 5, Levi is a religious title; elsewhere it may be a name.
        if tape == 5 and 400 <= start < 540:
            pieces[index], extra = re.subn(
                r"(?<!\w)Levi(?!\w)", lambda match: f"*{match.group(0)}*",
                pieces[index], flags=re.IGNORECASE,
            )
            count += extra
    return "".join(pieces), count


def main():
    for number in range(1, 10):
        path = ROOT / "transcripts" / f"tape-{number}.json"
        data = json.loads(path.read_text())
        count = 0
        for segment in data["segments"]:
            segment["text"], marked = mark_text(segment["text"], number, segment["start"])
            count += marked
        if count:
            note = " Clear non-English terms are marked with Markdown italics; uncertain readings are unchanged."
            if note not in data["method"]:
                data["method"] += note
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
            if number >= 3:
                output = ROOT / "tapes" / f"tape-{number}" / "transcript-draft.txt"
                source_name = data["sources"][0]["track"]
                output.write_text(text_export(
                    number, source_name, "Whisper large-v3 with contextual corrections", data["segments"]
                ))
        print(f"Tape {number}: {count} terms marked")


if __name__ == "__main__":
    main()
