# WatchZekal v2: text-only adaptation and legible bilingual video

From `song_subtitler`:

```bash
python rhyme_text.py --source reviewed-original.srt --dry-run
python rhyme_text.py --source reviewed-original.srt --output hebrew.srt --run
python render_watch.py --audio song.mp3 --source reviewed-original.srt --target hebrew.srt --title "Song title" --artist "Artist" --theme halo --accent teal --motif rings --output song-v2.mp4
python -m unittest -v test_align_watch.py test_rhyme_and_style.py
```

The paid command sends text only to Google. It defaults to `gemini-4-argon` with Medium thinking, one request and a token ceiling. Availability depends on the Google account. Set `GEMINI_API_KEY` through a secure environment configuration. A missing credential, unavailable model, incomplete response, or invalid/duplicated cue IDs fail closed without an automatic retry or fallback. You can validate a known response offline with `--response-file`. Read the review JSON and check words, rhymes and reading time before render.

Classic remains the default renderer. Halo and Folio are explicit choices. Palette and motif variations stay near the edges. The renderer measures actual glyph widths, respects supplied logical breaks, and will not commit a video if either language needs more than two lines in its fixed area. Review warnings for 3+ total lines or high density. If a cue needs editorial restructuring, split corresponding source and Hebrew at a confirmed sung phrase boundary, not by mechanically slicing a timestamp. Preserve logical bidi order; RAQM provides shaping. A/B the look using the same cue with actual playback controls visible.

For YouTube, use a short exact song/artist title and native metadata localization. Design a distinct thumbnail with one subject and large legible words; do not rely on the video subtitle frame. Test imagery vs typography on the same eligible video with title fixed, then compare watch-time share and source-segmented CTR, not CTR alone. Keep any media private until authorized and rights checked.
