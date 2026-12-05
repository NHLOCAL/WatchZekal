# Repeatable song subtitle workflow

For every licensed or otherwise authorized recording, put the audio, reviewed source SRT, optional stanza notes, and optional title-card and credit-card artwork in a private local working folder. Do not commit the media, transcriptions, paid outputs, or API credentials. Use the same code and one JSON manifest per song:

```json
{
  "title": "Synthetic Example",
  "artist": "Example performer",
  "audio": "original.wav",
  "source": "source-reviewed.srt",
  "hebrew": "hebrew-review.srt",
  "video": "example-preview.mp4",
  "context": "stanza-notes.md",
  "intro_image": "intro.jpg",
  "intro_baked": true,
  "outro_image": "alef-bot-credit.png",
  "caption_image": "caption-background.jpg",
  "theme": "paper",
  "accent": "amber"
}
```

Everything resolves relative to the manifest. `intro_image` is optional. Baked title cards (the default with an image) already contain large serif title, artist and the current brand mark. For unlettered art set `intro_baked: false`; an optional `title_font` points to a local serif TTF, not the subtitle font. Subtitle typefaces come from the repo's assets directory or the optional `assets` folder.

For the credit at the end of each song, point `outro_image` to a local 16:9 card with the current Alef Bot logo and the exact text **תומלל ותורגם באמצעות אלף בוט**. Do not put a link on the card. The same approved card can be reused across manifests. The credit fades in gently from a matching paper color over 0.60 seconds, then stays fully visible; the fade is part of the card’s existing duration. Nothing is drawn over lyrics. It shows the card during the final 3.5 seconds to the nearest video frame (or the configured `outro_seconds`, range 1–30), never before the last subtitle ends. A longer instrumental tail plays normally before the card appears. If the remaining tail is shorter than the requested duration, it pads only the shortfall with silence. The full original audio is kept. The low-level renderer leaves the original output unchanged if no outro is supplied.

Set `theme` to `night` for off-white source and pale-teal Hebrew on warm charcoal, without a divider, frame, or decorative motif. Subtitle sizes and placement stay the same as `paper`. Optional `caption_image` uses a prepared 16:9 background for the caption sequence, including gaps between lyrics. It is fit/cropped without dimming or drawing any divider, and does not change the intro or end card. Keep the text area dark and low-detail for `night`; check contrast at phone scale before rendering.

1. **Prepare the source.** Verify it against the same performance; identify rough words and repeated refrain. Start with one natural sung clause per cue when possible. In English source passages, use readable Latin-script spellings for embedded Hebrew terms, matching the audio and keeping spelling consistent. Preserve Hebrew script for genuine Hebrew or Yiddish passages, and keep the Hebrew translation in Hebrew. In `stanza-notes.md`, list stanza cue ranges, factual context, and any useful rhyme opportunities in source stanzas that actually rhyme; don't add third-party lyrics or secrets. Do not require rhyme in an unrhymed source stanza. In rhymed stanzas, accurate meaning and natural Hebrew take priority over rhyme.
2. **Preview cost and inputs.** `python song_subtitler/produce_song.py song.json plan` shows stages without running them. `python song_subtitler/produce_song.py song.json translate` sizes the text without calling the API. Only when ready, `python song_subtitler/produce_song.py song.json translate --live` sends one text-only Argon request; the script never re-transcribes audio or retries automatically. Use a configured authenticated environment and never place the key in the manifest. For regression tests use `translate --response-file reviewed-response.json` instead.
3. **Review and check.** `python song_subtitler/produce_song.py song.json check` verifies exact shared IDs/timecodes and measures the renderer's nominal font width. More than one physical row in either language blocks rendering. Shorten Hebrew without losing meaning, or split both languages at a reviewed sung boundary and keep IDs/timecodes identical on the two SRTs. Fast reading and very short/long intervals are separate advisory flags. Optional MMS review is described in [LYRIC_V2.md](LYRIC_V2.md); it is an audit, not a bulk timing replacement.
4. **Render privately.** `python song_subtitler/produce_song.py song.json render` rechecks the lyrics and writes a local video. No network request or upload is made. Existing video/translation files aren't overwritten; choose new outputs for new revisions. Check the first vocal phrasing, a rapid caption and the final one at phone scale before any separately approved publication.

For multiple songs, reuse the same four commands on multiple manifests. Keep planning, editable translation output and rendering separate so an artwork or layout correction does not require another billed translation.

### Standard end credit

The manifest workflow uses the bundled Alef Bot end card by default. It credits the tool without a link or fake button and stays clear of the lyrics. Use prepared per-song illustration variants via `caption_image` with `theme: night`; keep both centered caption bands free from visual noise and verify light type at phone size. A separately specified `outro_image` takes precedence. The lower-level renderer does not add a card unless explicitly enabled.
