# Optional word-timing audit

See [the canonical song workflow](SONG_PIPELINE.md) for all production steps.
When timing is visibly off, first listen to the same performance and compare existing source
anchors with isolated vocals. `python song_subtitler/review_mms.py --help` describes the optional
local JSON report; the upstream Meta alignment model is CC BY-NC, so do not run it for
commercial work without separate permission. Treat output as a review aid, never automatic
replacement. Check lyrics with stretched notes, repeated words, exposed instrumentals,
Yiddish phonetics and large disagreements by ear. Record which boundaries were reviewed,
which came from the source, and which are estimates.

## Checking a finished song

1. Select one exact recording and the SRT pair used for that export. When several versions exist, resolve the input to a single file before starting FFmpeg. Use a new output path and `-n` for extraction. Keep the original and older exports intact.
2. Compare the source SRT directly with the audio track. Request audio-only windows when using Video Understanding. Preserve the time origin, check any opener offset and sample the beginning, middle and end against the export. Overlap listening windows at phrase boundaries. If media was omitted by a tool, retry with a supported audio path before drawing conclusions.
3. Listen for the first sung consonant, held notes and the start of the next phrase. Replay questionable cuts starting at the proposed boundary. Use separated vocals and acoustic peaks as supporting evidence. Check each refrain separately, especially when lead and backing voices overlap. Mark inferred cues in a quiet fade.
4. Apply each reviewed change to both languages. Account for the 40 ms frame grid, allow the text to become legible as the voice enters, and bridge tiny holes between continuous phrases. Retain genuine rests. Run `check`, then confirm the visible transitions in the rendered MP4. Preserve version-specific SRTs with the exports they describe.
