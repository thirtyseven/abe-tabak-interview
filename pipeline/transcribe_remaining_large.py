"""Transcribe Tapes 3–9 with the cached full Whisper large-v3 model.

Outputs are private working files. Passage alignment and public draft exports
are produced separately by build_remaining_transcripts.py.
"""

import argparse
import json
from pathlib import Path

import mlx_whisper
from huggingface_hub import snapshot_download


MODEL = "mlx-community/whisper-large-v3-mlx"
ORDER = (3, 7, 5, 6, 8, 4, 9)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_root", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    model = snapshot_download(MODEL, local_files_only=True)

    for number in ORDER:
        recordings = list((args.source_root / f"Abe Tabak {number}").glob("*.m4a"))
        if len(recordings) != 1:
            raise ValueError(f"Tape {number}: expected one source track, found {len(recordings)}")
        destination = args.output_dir / f"R{number + 5:02d}.json"
        if destination.exists():
            print(f"Tape {number}: already transcribed", flush=True)
            continue
        print(f"Tape {number}: transcribing {recordings[0].name}", flush=True)
        result = mlx_whisper.transcribe(
            str(recordings[0]), path_or_hf_repo=model, language="en",
            condition_on_previous_text=False, word_timestamps=False,
            temperature=(0.0, 0.2, 0.4),
        )
        data = {
            "model": MODEL,
            "recording": {"id": f"R{number + 5:02d}", "track": recordings[0].name},
            "detected_language": result.get("language"),
            "segments": result.get("segments", []),
        }
        destination.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        print(f"Tape {number}: saved {len(data['segments'])} passages", flush=True)


if __name__ == "__main__":
    main()
