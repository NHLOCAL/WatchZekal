# WatchZekal v2: text-only adaptation and legible bilingual video

From `song_subtitler`:

```bash
python rhyme_text.py --source reviewed-original.srt --dry-run
python rhyme_text.py --source reviewed-original.srt --output hebrew.srt --run
python render_watch.py --audio song.mp3 --source reviewed-original.srt --target hebrew.srt --title "Song title" --artist "Artist" --theme halo --accent teal --motif rings --output song-v2.mp4
python -m unittest -v test_align_watch.py test_rhyme_and_style.py
```

The paid command sends text only to Google. It defaults to `gemini-4-argon` with Medium thinking, one request and a token ceiling. Availability depends on the Google account. Set `GEMINI_API_KEY` through a secure environment configuration. A missing credential, unavailable model, incomplete response, or invalid/duplicated cue IDs fail closed without an automatic retry or fallback. You can validate a known response offline with `--response-file`. Read the review JSON and check words, rhymes and reading time before render.

Classic remains the default renderer. Halo and Folio are explicit choices. Palette and motif variations stay near the edges. The renderer measures actual glyph widths, respects supplied logical breaks, and will not commit a video if either language needs more than two lines in its fixed area. Use `--strict-two-lines` for exactly one row per language at the theme’s nominal size; the command then stops at the offending cue instead of shrinking. Review warnings for 3+ total lines or high density when using the default mode. If a cue needs editorial restructuring, split corresponding source and Hebrew at a confirmed sung phrase boundary, not by mechanically slicing a timestamp. Preserve logical bidi order; RAQM provides shaping. A/B the look using the same cue with actual playback controls visible.

For YouTube, use a short exact song/artist title and native metadata localization. Design a distinct thumbnail with one subject and large legible words; do not rely on the video subtitle frame. Test imagery vs typography on the same eligible video with title fixed, then compare watch-time share and source-segmented CTR, not CTR alone. Keep any media private until authorized and rights checked.

### Optional opener artwork

Pass `--intro-image ../private/opener.jpg` to use local artwork before the first cue. Crop is centered and the area under the title is dimmed for contrast; it does not change the lyric background. Pass `--title-font ../private/title-serif.ttf` to use a local serif face for the title only, with glyphs for the title's language. For a finished title card that already includes lettering, add `--intro-baked`: the image is only fitted/cropped, without dimming or overlaid text. A cue from frame zero leaves no opener, so neither switch shifts lyrics or audio. Do not copy song assets into this repository.

### Optional local timing review

For eligible **noncommercial research only**. Meta releases the [MMS model weights under CC BY-NC 4.0](https://github.com/facebookresearch/fairseq/tree/main/examples/mms#license). No weights are bundled. Do not use this workflow for commercial production unless you have separate permission. The normal subtitle renderer does not need these dependencies.

In a separate environment, install matching `torch==2.8.0` and `torchaudio==2.8.0` (CPU wheels are sufficient), plus SciPy and Uroman. Crop a local PCM WAV excerpt of at most 40 seconds encompassing the specified cue IDs; give its absolute start time as `--offset`. Include natural padding, and optionally pass a local vocals stem of the exact same excerpt.

```bash
python review_mms.py --noncommercial --srt ../private/source.srt --mix ../private/mix.wav --stem ../private/vocals.wav --lang yid --first 1 --last 5 --offset 24.0 > ../private/timing-review.tsv
```

The first run downloads Meta's checkpoint (~1.18 GiB); inference is local, with no audio upload. The command only prints a TSV, never alters captions. Use large start disagreements to select listening checks. Compare stem and mix when helpful; a token score is not a calibrated accuracy measure. Yiddish is romanized with Uroman, not pronunciation-verified. A forced match can be wrong if the lyrics have errors, and notes often remain audible after the last aligned character. Do not automatically trim subtitle holds or trust cue ends touching the crop edge.
