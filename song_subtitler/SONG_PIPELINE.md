# WatchZekal lyric-video workflow

Keep authorized audio, references, SRTs, per-song artwork, outputs, and keys out of Git. A visual revision never needs another transcription or translation call. No automatic publishing.

## Setup

Install `pip install -r song_subtitler/requirements-render.txt` (Pillow with RAQM), FFmpeg/FFprobe, and static Noto Sans and Noto Sans Hebrew Regular/Bold TTFs. The four unmodified fonts can also go in the manifest’s `assets` directory or its `fonts/` subdirectory. Put a local `song.json` beside the inputs; paths are relative to it:

```json
{
  "title": "Song title",
  "artist": "Performer",
  "audio": "original.wav",
  "source": "source.srt",
  "hebrew": "hebrew.srt",
  "intro_image": "intro.jpg",
  "caption_image": "caption.jpg",
  "video": "song-v01.mp4"
}
```

Use [song_style.json](song_style.json) for defaults and [its schema](song_style.schema.json) for overrides. A manifest can supply partial `style` inline or a file path; pass that same override to `split_pair.py --style` when splitting.

## Lyrics and timing

1. **Verify the recording.** Check performance/version, uncertain words and repeats against the audio and authorized references. In English passages transliterate embedded Hebrew terms into Latin letters as sung; genuine switches keep their own script. Set the first cue at the first sung words, not at an introduction marker. For timing uncertainty, use the [optional timing audit](LYRIC_V2.md), then listen to the result. For audio transcription prompts, `python song_subtitler/lyric_punctuation.py` prints reusable instructions offline.
2. **Translate text once.** `python song_subtitler/produce_song.py song.json translate` previews a request. Add `--live` for one authorized text-only Argon/Medium call, or `--response-file reviewed.json` to reuse a response offline. Optional `context` gives a local notes file. Preserve meaning, imagery and voice; favor natural Hebrew over calques, especially from Yiddish. Read the Hebrew on its own and then check it against the original. Rhyme only when the source rhymes and a natural equivalent works.
3. **Pair and review.** Match IDs and timestamps; one row per language, one centered Hebrew-styled row only when both display texts are identical. Keep both SRTs. If a cue is too wide, shorten faithfully or split at sung phrase boundaries. Review changed/split cues with their neighbors for semantic alignment; correct anchors alone are not enough. Review `unreviewed_phrase_pairs`, listen to estimated timings, and use `split_pair.py --require-phrase-pairs` for final splits.
4. **Check both tracks.** Run `python song_subtitler/produce_song.py song.json check` for layout, pacing, shared cues and punctuation flags. End plain cues without a comma or period, including before a closing quote. Keep meaningful internal marks and real questions/exclamations; align emphasis across languages without copying syntax. No ellipses for ordinary cue breaks. See [Netflix’s Hebrew lyric guidance](https://partnerhelp.netflixstudios.com/hc/en-us/articles/220636427-Hebrew-Timed-Text-Style-Guide).

## Artwork

If approved art is missing, generate it with the image tool rather than asking the user to supply it or using a placeholder SVG. Generate a clean, text-free 16:9 opener and its matching caption plate. Add titles and branding in code.

Aim for an illustrated record sleeve or book cover, not a film still: one simple, identifiable motif from a specific line, image or moment in the song. Prefer objects, places or gestures shown through their traces rather than people. Choose the medium per song: quiet gouache and pencil, grainy ink or risograph, textured paper relief, or a spare typographic poster with a small illustration. Keep it tactile and restrained, not glossy, photoreal, crowded or generically gloomy. Let light, a printed shape or texture carry across the frame into the title area; avoid two visibly disconnected halves. Keep the song title large enough to lead at phone size. The approved examples use an open prayer book by a window for Tatty, and a blue doorway with a small scarf for Bald Bald. Treat them as examples of song-specific storytelling, not templates to copy.

For a new visual direction, try a few distinct small samples before producing a batch. Let the songs vary; the typography and lockup make them a series.

### Art continuity gate

- **Use the right reference.** Recover and edit the original caption plate for a correction; use the approved clean opener as primary reference for a new companion. Compare two approved opener/caption pairs. If using a multi-image board, remove gutters before fitting the individual plate to 16:9.
- **Preserve the scene.** Match the subject, relative size, placement, palette, and drawing style. Compare the actual final crops side by side; a small zoom-out may help, but no blanket zoom or dark filter. Background shapes may bleed; keep key details inside the frame unless intentional. Change only the requested detail when correcting an approved plate, and verify it in the resulting image.
- **Make room for both lines.** Preview the longest real cue at phone scale. Use subdued inks under the text. If detail still competes with either line, set `"caption_blur": true` for one fixed, softly feathered backdrop that softens brighter areas more than dark ones. Tune `style.panel` only if needed. Skip it on already softened art or when both lines are legible. Don’t darken the entire image or shrink the type. Noto Sans Regular/Bold stays close, without a divider.

Build the opener with `python song_subtitler/opener_title.py clean-art.png opener.json intro.jpg` (`title_lines`, `artist`, optional `style.opener`). Preserve the quiet right-side title field, Suez One title/David Libre credit, long-title spacing, and fixed green **זה קל / מילים ותרגום** lockup. `opener_brand.py` can add only the lockup to an already designed unbranded title card.

## Render and sample

- **Opening and captions:** Under 3 seconds to the first lyric adds 5 seconds of silent opener (`style.short_intro.lead_in_ms: 0` disables). Only the rendered timeline shifts: audio, both cue tracks and musical windows stay together. The opener dissolves before the lyric; cue fades stay within the cues and are skipped at crowded edges. Adjust `style.caption_fades` for overrides.
- **Instrumental motion:** Optional `"instrumental_motion": [[12.0, 25.0]]` uses recording-relative seconds and requires listening to each ≥8-second range; a subtitle gap alone isn’t evidence. No overlap with words or sponsor. Use the existing artwork mid-song, not a second title card.
- **Ending:** The [local HTML sponsor](../assets/brand/alefbot-sponsor.html) runs 20 seconds including a muted 1.28-second dissolve, after the last cue and over at most the final 10 seconds of audio. If the last cue ends within 2.5 seconds of the audio end or slightly beyond it, hold the clean art for about 1.5 silent seconds after both finish. No extra hold when there is already a longer musical tail. Override via `style.sponsor` (`post_song_pause_ms: 0` disables the hold). Keep the stationary copy and right-side logo; only the background waves move.

`python song_subtitler/produce_song.py song.json render` rechecks and produces a versioned private MP4 without overwriting files. The first HTML sponsor render needs Node.js 22+ and Chromium (`CHROMIUM_BIN`); later renders use the local cache (`WATCHZEKAL_CACHE_DIR`). An explicit silent 1280×720, 25 fps `outro_video` matching the configured duration is supported. Sample the title dissolve, long and changed cues, any art overlap and the final transition in the actual MP4; don’t inspect every frame.
