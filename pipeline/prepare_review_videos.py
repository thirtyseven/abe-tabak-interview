"""Wrap Tapes 3–9 audio in MP4 review videos for private YouTube upload.

The source audio is copied without transcoding. Generated media remains under
pipeline/output/ and must not be committed to Git.
"""

import argparse
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STILL = ROOT / "site" / "original-still.jpg"


def probe(path):
    return json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration:stream=codec_type,codec_name", "-of", "json", str(path),
    ]))


def prepare(number, source_root, output_dir):
    folder = source_root / f"Abe Tabak {number}"
    sources = list(folder.glob("*.m4a"))
    if len(sources) != 1:
        raise ValueError(f"Expected one audio track for Tape {number}; found {len(sources)}")
    source = sources[0]
    output = output_dir / f"tape-{number}.mp4"
    source_duration = float(probe(source)["format"]["duration"])
    if not output.exists():
        subprocess.run([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-loop", "1", "-framerate", "1",
            "-i", str(STILL), "-i", str(source),
            "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2",
            "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-crf", "28",
            "-r", "1", "-pix_fmt", "yuv420p", "-c:a", "copy", "-shortest",
            "-movflags", "+faststart", str(output),
        ], check=True)
    result = probe(output)
    codecs = {stream["codec_type"]: stream["codec_name"] for stream in result["streams"]}
    if codecs.get("audio") != "aac" or codecs.get("video") != "h264":
        raise ValueError(f"Unexpected codecs in {output}: {codecs}")
    duration = float(result["format"]["duration"])
    if abs(duration - source_duration) > 2:
        raise ValueError(f"Duration mismatch for Tape {number}: {source_duration} vs {duration}")
    print(f"Tape {number}: {output} ({duration:.1f}s, {output.stat().st_size // 1024 // 1024} MiB)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_root", type=Path, help="Folder containing Abe Tabak 3 through Abe Tabak 9")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "pipeline" / "output" / "review-videos")
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for number in range(3, 10):
        prepare(number, args.source_root, args.output_dir)


if __name__ == "__main__":
    main()
