# WatchZekal lyric-video workflow

Use this for any authorized recording. Keep audio, references, SRTs, generated per-song artwork, outputs, and credentials out of Git. The editor and renderer are separate: only an explicit text-translation request uses the network, and a design revision never calls the API again.

## One manifest, one runner

Create `song.json` beside your local inputs:

```json
{
  "title": "Synthetic example",
  "artist": "Example performer",
  "audio": "original.wav",
  "source": "source-reviewed.srt",
  "hebrew": "hebrew-review.srt",
  "intro_image": "intro-baked.png",
  "caption_image": "caption-background.png",
  "caption_blur": true,
  "video": "example-v01.mp4"
}
```

All paths resolve beside the manifest. Install `pip install -r song_subtitler/requirements-render.txt`; Pillow must include RAQM. Install FFmpeg/FFprobe and the compatible static Noto Sans and Noto Sans Hebrew Regular/Bold TTFs (e.g. Debian `fonts-noto-core`), or place the four unmodified faces in the optional manifest `assets` directory or its `fonts/` subdirectory. Do not substitute similarly named variable fonts.

1. **Verify the recorded source.** Identify the exact recording/version; verify questionable words, repeats and names against authorized sources and the audio. In English passages put embedded Hebrew terms in readable Latin transliteration that follows the recording; genuine switches into Hebrew/Yiddish keep their own script. Choose accurate timing at sung phrases; use [timing audit](LYRIC_V2.md) only when useful. If you transcribe with Gemini, include the reusable instructions printed by `python song_subtitler/lyric_punctuation.py` in the audio prompt. This command makes no API call.
2. **Translate the text, not the audio.** `python song_subtitler/produce_song.py song.json translate` previews request size. Append `--live` for exactly one bounded text-only Argon/Medium request in an approved authenticated environment, or `--response-file reviewed.json` to reuse a response without network. Optional `context` points to a local notes file. Preserve meaning, distinctive imagery and the singer's voice while writing natural, correct, memorable Hebrew. In Yiddish especially, replace calqued syntax and idioms with familiar Hebrew at the same register; keep an image when it carries meaning. Read the Hebrew on its own, then compare it to the original. Prefer a fluent, faithful line over a literal or forced one. Rhyme where the source rhymes and a natural/faithful equivalent exists; don't force rhyme in an unrhymed source. Review what the model returns.
3. **Pair and check.** Each cue uses the same ID and timings in both tracks. Render at most one row per language. If both would show identical text, display one centered row (Hebrew styling); keep both timed SRT tracks untouched. Similar wording or different meaningful punctuation does not merge. The checks list shared cue IDs and use precisely the same Noto font metrics as `python song_subtitler/produce_song.py song.json check`. If too wide, shorten without losing sense or split both lines at natural sung boundaries. `split_pair.py --help` supports reviewed phrase splits and local timing anchors; use `--require-phrase-pairs` for final work. `layout.json` distinguishes reviewed, original, and estimated timing; listen to estimates, don't treat them as alignments. Review reading-speed warnings; they do not block render by themselves.
4. **Review the meaning and artwork separately.** Read source and translation side by side before rendering. Inspect every changed or automatic split and its neighbors: each display interval should carry the same idea in both tracks, in the same order as the performance. Matching cue IDs, sensible widths and acoustic anchors do not prove semantic alignment. Use `unreviewed_phrase_pairs` in the splitter report to find drafts, then review and record the paired breaks; use strict mode for final exports. Inspect each distinct artwork once against the chosen references and the song, including visible content, factual details, spelling, and how the art sits under the type. Resolve or flag anything uncertain.
5. **Render and verify.** `python song_subtitler/produce_song.py song.json render` rechecks and produces a versioned private MP4 without overwriting an existing output or contacting an API. At phone scale sample representative timestamps around changes, difficult cues, and the opener/outro. Check legibility and transitions; do not inspect or send every frame. No automatic upload or publishing.

## Visual profile

Use unique 16:9 artwork per song. Keep a quiet light field for the title on the right, with the illustration integrated rather than split by a hard edge. To bake the approved opener, run `python song_subtitler/opener_title.py clean-art.png opener.json intro.jpg`. The JSON contains `title_lines` (an array), `artist`, and optionally `style.opener` placement, sizes and ink overrides. The title is Suez One and the artist is David Libre, centered together in the same ink. On long titles preserve the extra vertical breathing room instead of squeezing the lines. The official mark and **זה קל / מילים ותרגום** stay at the top right in the fixed logo green, one size and one baseline. The fonts are bundled with their OFL notices. Given an existing unbranded title card, `opener_brand.py` can still add just the mark/label. Use a clean dark caption adaptation of the same imagery. For unblurred artwork enable the fixed local panel with `caption_blur: true`; omit it if the image already includes the panel. This avoids applying two blur passes, and there is no divider.

### Art continuity gate

1. **Start with references, not a text prompt alone.** Open the clean approved opener, the previous caption plate if it exists, and at least two accepted opener/lyrics pairs. When creating a companion from scratch, use this song’s clean opener as the primary image reference. For a local correction, recover the original caption plate or its crop recipe first and use that plate as the primary reference, with the opener as a secondary reference. If the plate came from a multi-image board, crop out its gutters before normalizing the individual plate to 16:9. Preserve the existing framing rather than guessing from the opener. Keep an approved opener unchanged when only its companion is being revised.
2. **Preserve the visual identity.** Keep the same subject, side and approximate scale, anchor shapes, palette family, texture and drawing technique. A darker or quieter field can support captions, but it should be a new drawing or faithful local adaptation of the same scene, not an unrelated composition and not a uniform dark filter. For example, Cry No More keeps the hillside and curved field; באלד באלד keeps the blue doorway, light and sweep of the terrain.
3. **Design for actual captions.** Leave the central text band quiet without shrinking the approved type. Protect important details by keeping high contrast away from the words first. Use the existing local soft panel only if real short/long cues still need it. Keep props and culturally or historically specific details accurate; inspect the final visible image itself rather than trusting its prompt.
4. **Compare before the full render.** Put the exact opener, the new clean plate, and representative real captions side by side. Compare the final 16:9 crops, not just the raw source files: check the motif’s relative width and height, visual anchor, and its clearance from the left/right/bottom edges. A subtle wider view is fine when it gives lyrics and the main subject breathing room. Let scenery or graphic sweeps bleed; keep identifying parts of the subject inside frame unless the approved composition explicitly crops them. Then check the longest two-line cue at phone scale and a frame near the title dissolve. If the two plates don’t look like the same scene or either caption line is hard to read, revise the plate before rendering the full song.

The approved default [style](song_style.json) keeps Noto Sans Regular source and Noto Sans Hebrew Bold translation close together, at 74/82px and up to 1088 px wide. The optional manifest `style` accepts a partial inline object or a path to an override JSON file, e.g. `{"panel":{"tint_opacity":0.41}}`. An override leaves all other fields unchanged; [schema](song_style.schema.json) lists valid overrides. If used, point `split_pair.py --style` to the same JSON (place inline overrides in a shared file before using both tools).

## Punctuation in both tracks

Use light, meaningful punctuation, following the [Hebrew lyric section of Netflix's timed-text guide](https://partnerhelp.netflixstudios.com/hc/en-us/articles/220636427-Hebrew-Timed-Text-Style-Guide). End plain phrases without a comma or period, including before a closing quote. Retain needed internal commas, geresh/gershayim, and true questions or exclamations. Don't add ellipses for ordinary cue breaks or mark every cue as sung in a dedicated lyric video. Both tracks should convey the same question or emphasis, but internal punctuation follows each language's syntax.

The translation prompt, split export, check, and renderer share the rule. Review `advisory_punctuation` in `check`; it lists cues where only one track signals a question or emphatic ending. Check nearby cues and the recording rather than copying punctuation blindly.

### Caption transitions

Longer cues beside a readable pause fade gently from or to the unchanged caption artwork. The fade stays within the cue, is capped at 400 ms by default, and has no effect on a cue edge with a gap under 360 ms. Short cues, adjacent or overlapping lyrics, title cards and the sponsor do not crossfade. When the title card has enough time to be read, it dissolves to the caption artwork over up to 1.2 seconds **before** the first lyric, without retiming it. The first longer cue may ease in over up to 160 ms; lyrics and title never overlap. For hard cuts set both `style.caption_fades.max_ms` and `intro_ms` to 0. Adjust `min_gap_ms` in the same profile.

## Instrumental movement (optional)

Verify the actual recording by ear before enabling motion; a gap in either SRT is not evidence that no one is singing. Set `"instrumental_motion": [[12.0, 25.0], [133.8, 147.0]]` in the song manifest to animate only these absolute-second ranges. Intervals must be at least eight seconds and cannot overlap a lyric cue or the sponsor. When present, a small indicator reacts to the audio locally and fades out inside each approved range. It sits on the existing opener or, mid-song, on the unchanged caption artwork. No titles reappear and no rendering behavior changes for songs that omit the field.

## Animated sponsor

The silent 20-second sponsor renders from [the approved local HTML](../assets/brand/alefbot-sponsor.html). It shows **תומלל ותורגם באמצעות אלף בוט** and **חפשו אותנו בגוגל** with the logo to the right, no ring or link, and moving waves behind stationary copy. It starts no earlier than the last ten seconds of the original audio, never over lyrics; if needed, only the shortage is added after the original audio. In the first 1.28 seconds of that slot, dissolve gently from the plain song artwork into the sponsor. The muted pale brand background reduces the jump from the dark lyrics frame without changing the layout or approved wording. The sponsor still occupies exactly 20 seconds by default (including its fade), title/logo never animate independently, and the fade starts after the last cue. Set `style.sponsor.fade_ms` to 0 for a hard cut or set `style.sponsor.tone` to `"original"` to keep the brighter background. The muted grade is applied during video composition; HTML layout and cache source are unchanged.

The first render needs Node.js 22+ and a local Chromium-family browser; set `CHROMIUM_BIN` if yours is not discovered. FFmpeg encodes the HTML locally with no external requests. All songs with the same source, assets and duration reuse the verified clip from the user's cache (override with `WATCHZEKAL_CACHE_DIR`); no MP4 belongs in the repo. For approved already-rendered drafts, an explicit `outro_video` remains supported: 1280×720, 25 fps, silent and exactly `style.sponsor.seconds`. The old still-card flag is only for archival reproduction.

**Intro and sponsor timing.** If the first lyric is under 3 seconds from the start
of the recording, the opener gets a 5-second silent lead-in. Only the rendered
timeline moves: audio, both subtitle tracks and any verified musical spans shift
together; the source audio and SRTs are never edited. To disable the lead-in for
a song, set `"style": {"short_intro": {"lead_in_ms": 0}}`. Set the first cue to the
actual first sung lyric rather than to a title or music annotation.

The HTML sponsor runs for 20 seconds by default, including its dissolve. It starts
after the last caption and overlaps at most the final 10 seconds of the original
audio, so extending the sponsor alone does not move it earlier into the song.
The duration and maximum overlap can be overridden in `style.sponsor`.

**Tight ending.** If the final cue ends at most 1 second before the recording ends
(including a cue ending exactly with or slightly after the audio), wait 1.2 seconds
after both have finished before starting the sponsor dissolve. Keep the clean song
background during that silent hold; no lingering words, no replay, and the 20-second
sponsor remains intact. A longer existing musical tail needs no extra hold. Set
`style.sponsor.post_song_pause_ms` to 0 to disable; adjust
`style.sponsor.near_end_threshold_ms` to change the trigger.
