# Transcription pipeline

This directory versions the scripts used to inventory, transcribe, diarize, align,
render, and upload the Abe Tabak recordings. GitHub Pages serves the generated
reader from `tapes/`.

## Main stages

1. `transcribe_collection.py` runs the initial Whisper large-v3-turbo pass.
   `transcribe_remaining_large.py` runs the full Whisper large-v3 model for
   Tapes 3–9, without previous-text conditioning or word timestamps.
2. `benchmark_yiddish.py` compares a Yiddish-focused Whisper model on a sample.
3. `diarize_tape1.py` and `diarize_remaining_tapes.py` run Pyannote Community-1
   speaker diarization.
4. `align_diarization.py` aligns turns with transcript passages and collapses
   obvious recognition loops into review markers.
5. `import_family_corrections.py` validates and merges an exported family-review
   batch into the canonical transcript.
6. `build_reader.py` builds a reader from recording configuration and canonical
   transcript data. `build_tape1_reader.py` remains a compatible Tape 1 command.
7. `prepare_review_videos.py` wraps each Tape 3–9 audio file in an MP4 with the
   archive still; `upload_private_youtube.py` uploads those review videos as
   private through the YouTube Data API.

## Rebuild transcript drafts for Tapes 3–9

The initial Whisper large-v3-turbo results had repeated words and excessive
ellipsis fragments. Rebuild the private ASR working files from the source audio,
then align them with the saved speaker turns and export the review drafts:

```sh
python3 pipeline/transcribe_remaining_large.py "/path/to/Abe Tabak tapes" pipeline/output/transcripts-large
python3 pipeline/diarize_remaining_tapes.py "/path/to/Abe Tabak tapes" pipeline/output/diarization
python3 pipeline/build_remaining_transcripts.py \
  "/path/to/Abe Tabak tapes" \
  pipeline/output/transcripts-large \
  pipeline/output/diarization .
python3 pipeline/apply_contextual_corrections.py
python3 pipeline/mark_non_english_terms.py
python3 pipeline/build_transcript_previews.py
```

The ASR rerun uses cached `mlx-community/whisper-large-v3-mlx` weights. The
diarizer uses `pyannote/speaker-diarization-community-1`. The builder aligns
its clusters without guessing identities, marks low-confidence passages, and
replaces clear repeated-recognition runs with audio-check markers. Its readable
text exports group nearby turns into timestamped paragraphs; canonical JSON
retains passage timing. These drafts still require family listening and review.
The contextual pass applies narrowly scoped corrections supported by nearby
conversation and recurring terms across the tapes. Each changed passage keeps
its original ASR wording and a correction record in canonical JSON, and is
marked for audio review. The text drafts are regenerated from that JSON.
In the priestly discussion, `kohen`/`kohanim` denote the religious status;
`Cohen` and `Cohn` are retained when the speakers discuss surnames.
The Markdown pass italicizes clearly identified non-English terms while leaving
proper names and uncertain machine readings alone. The preview builder creates
browser pages only for tapes still listed under `upcoming` in
`site/collection.json`. These pages display the transcript and review flags;
they do not contain audio players and cannot replace a published audio reader.

## Prepare review audio

Run `python3 pipeline/prepare_review_videos.py "/path/to/Abe Tabak tapes"` to
create the seven MP4 review videos in ignored `pipeline/output/review-videos/`.
The script copies the AAC audio, adds a still image, and verifies each output's
codecs and duration. Keep both source audio and generated videos out of Git.
Upload through `upload_private_youtube.py` only with the owner's authorization.
The script starts every upload as private; the owner changes visibility to
unlisted before a public reader can play its embed. Copy the resulting video ID
into the tape's recording config, then build and publish the reader.

## Rebuild readers

From the repository root:

```sh
python3 pipeline/build_reader.py recordings/tape-1.json
python3 pipeline/build_reader.py pipeline/fixtures/recording.json --preview --output work/reader-fixture/index.html
```

The first command reads `transcripts/tape-1.json` and writes the published
`tapes/tape-1/index.html`. The second builds a small synthetic recording in an
ignored working directory, proving that the same template and assets accept a
different media ID, speaker list, chapters, transcript, and storage key. The
fixture media ID is deliberately not a real video. `--preview` requires an
explicit output outside the published site. To add another recording,
create a config following `recordings/tape-1.json`, point `transcript` at its
canonical JSON, and set its published `output` path. Paths in a config are
relative to that config file. `--output` overrides the configured output.

`pipeline/reader_template.html`, `tapes/assets/reader.css`, and
`tapes/assets/reader.js` are the shared interface source. Each generated page
contains recording-specific HTML and a small JSON configuration for the shared
JavaScript. Build and commit source files and generated HTML together. Tape 1's
storage key (`abe-tabak-tape1-corrections-v1`), export format
(`abe-tabak-family-corrections-v1`), filename, and media ID are retained so
existing browser corrections and export files continue to work.

## Rebuild the collection homepage

From the repository root, run `python3 pipeline/build_collection_homepage.py`
after building the tape readers and any remaining transcript preview pages.
It reads `site/collection.json` and `site/collection_template.html`, then writes
the published root `index.html`. The homepage stylesheet and the original
interview still are in `site/`. The original video reader remains unchanged at
`Abe_Tabak_interview.html`.

Collection status labels live only in `site/collection.json`. Published audio
reader links are derived from each recording's config `output` path, so a live
card cannot point to a missing reader. Move a tape number from `upcoming.numbers`
to `featured` only when its reader is ready to publish; then rebuild and commit
the homepage and source data together. The builder checks that the original
video and every numbered tape appear exactly once.

Reviewed transcript data is committed under `transcripts/`. Original browser
exports remain in local archival storage because they may contain private family
notes; Git history records the resulting published changes. Recordings, working
transcripts, model caches, OAuth secrets, and refresh tokens stay outside Git.
Python dependencies are recorded in `requirements.txt`; FFmpeg is also required.
