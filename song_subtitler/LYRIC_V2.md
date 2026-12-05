# Optional word-timing audit

See [the canonical song workflow](SONG_PIPELINE.md) for all production steps.
When timing is visibly off, first listen to the same performance and compare existing source
anchors with isolated vocals. `python song_subtitler/review_mms.py --help` describes the optional
local JSON report; the upstream Meta alignment model is CC BY-NC, so do not run it for
commercial work without separate permission. Treat output as a review aid, never automatic
replacement. Check lyrics with stretched notes, repeated words, exposed instrumentals,
Yiddish phonetics and large disagreements by ear. Record which boundaries were reviewed,
which came from the source, and which are estimates.
