"""Run Pyannote Community-1 on Tapes 3–9 and save private speaker turns."""

import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
import torch
from huggingface_hub import get_token
from pyannote.audio import Pipeline
from scipy.io import wavfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_root", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    pipeline = Pipeline.from_pretrained(
        "pyannote/speaker-diarization-community-1", token=get_token()
    )
    if torch.backends.mps.is_available():
        pipeline.to(torch.device("mps"))

    for number in range(3, 10):
        folder = args.source_root / f"Abe Tabak {number}"
        sources = sorted(folder.glob("*.m4a"))
        if len(sources) != 1:
            raise ValueError(f"Expected one audio track in {folder}; found {len(sources)}")
        source = sources[0]
        output = args.output_dir / f"tape-{number}-diarization.json"
        if output.exists():
            print(f"Skipping Tape {number}: diarization already exists", flush=True)
            continue
        wav = args.output_dir / f"tape-{number}-mono.wav"
        subprocess.run(
            ["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(source),
             "-ac", "1", "-ar", "16000", str(wav)],
            check=True,
        )
        sample_rate, samples = wavfile.read(wav)
        if samples.dtype == np.int16:
            samples = samples.astype(np.float32) / 32768.0
        else:
            samples = samples.astype(np.float32)
        waveform = torch.from_numpy(samples).unsqueeze(0)
        result = pipeline(
            {"waveform": waveform, "sample_rate": sample_rate},
            min_speakers=2,
            max_speakers=6,
        )
        annotation = result.exclusive_speaker_diarization
        turns = [
            {"start": round(turn.start, 3), "end": round(turn.end, 3), "speaker": speaker}
            for turn, _, speaker in annotation.itertracks(yield_label=True)
        ]
        speakers = sorted({turn["speaker"] for turn in turns})
        output.write_text(json.dumps({"speakers": speakers, "turns": turns}, indent=2) + "\n")
        print(f"Tape {number}: {len(speakers)} speaker clusters, {len(turns)} turns", flush=True)
        wav.unlink()


if __name__ == "__main__":
    main()
