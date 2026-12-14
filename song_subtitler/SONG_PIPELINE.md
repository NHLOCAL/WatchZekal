# WatchZekal lyric-video workflow

Keep authorized audio, references, SRTs, per-song artwork, outputs, and keys out of Git. A visual revision never needs another transcription or translation call. No automatic publishing.

## Song workspace

Use the existing project directory when one is provided. For a new song, use one private directory per recording, for example `output/songs/<song-id>/` under the repo's ignored `output/` directory. Create folders as needed and keep `song.json` at the project root. Prefer relative paths so the project can move as a unit.

| Location | Keep here |
| --- | --- |
| `inputs/` | The selected recording or a manifest path to its existing copy, plus any authorized lyrics reference needed to reproduce the work |
| `subtitles/` | Verified source and Hebrew SRTs, plus the saved translation response and review sidecar when available |
| `art/` | Accepted `opener-clean.png`, composed `intro.jpg` and accepted `caption.jpg` |
| `exports/` | Versioned MP4s selected for delivery or specifically kept for comparison |
| `.tmp/` | Replaceable drafts, converted audio, candidate art, sampled frames, test renders and diagnostic files. Give concurrent runs separate subdirectories. |

Keep one short `WORKLOG.md` in the project root. Update it when a stage is verified or work pauses. Record the recording version, lyric source URL or direct-transcription result, model and settings used, the latest verified stage, accepted artifact paths, and the next unresolved item. For accepted artwork, record the chosen direction and references. Keep the notes brief and link to files by relative path.

At each checkpoint, promote the accepted files to their durable locations, update `song.json` and the work log, and remove rejected candidates once the relevant check has passed. After verifying the final MP4, confirm that the manifest and work log point to files that still exist and that the accepted clean opener is available for future revisions. Then delete the disposable files created by the run, including failed exports and leftover render scratch it owns. Resolve the paths before deleting and confirm that each target is inside the song workspace and belongs to the current run. If work stops before verification, keep only the drafts or diagnostics needed to resume and note their paths. Preserve existing project files, originals, approved versions and shared caches.

## Setup

Before a batch, confirm FFmpeg and FFprobe are on `PATH` and run `python -c "from PIL import features; assert features.check('raqm')"`. Use `python -m pip install -r song_subtitler/requirements-render.txt` for Python dependencies. Reuse a shared `assets` directory or its `fonts/` subdirectory with static Noto Sans and Noto Sans Hebrew Regular/Bold TTFs. Chromium and Node.js are needed when the local HTML sponsor cache is cold. Example `song.json`:

```json
{
  "title": "Song title",
  "artist": "Performer",
  "audio": "inputs/original.mp3",
  "source": "subtitles/source.srt",
  "hebrew": "subtitles/hebrew.srt",
  "intro_image": "art/intro.jpg",
  "caption_image": "art/caption.jpg",
  "video": "exports/song-v01.mp4"
}
```

Run the examples from the repo root, using your own song directory in the input and output paths. Use [song_style.json](song_style.json) for defaults and [its schema](song_style.schema.json) for overrides. A manifest can supply partial `style` inline or a file path; pass that same override to `split_pair.py --style` when splitting.

## Source transcription

Identify the exact recording before spending a model call or generating art. Prefer an existing authorized file. Check the performer, edition and duration, and compare with a trusted sample when different copies might be mislabeled. Change source if a download path is repeatedly blocked.

1. **Find the source lyrics.** Before transcribing a new song, search the web for the full lyrics. Use the title, performer, and recording version to identify the closest match. Prefer an authorized source when available.
2. **Draft the source SRT.** Use the transcription command below. It previews locally by default. Add `--live` for one authorized request to Gemini using `GEMINI_API_KEY`. Gemini 4 Argon with `MEDIUM` thinking is the preferred default. Use `--model` to select another compatible model explicitly. Save lyrics found online in a local UTF-8 text file and pass it with `--lyrics-file`. The command sends the reference and the recording together using a fixed prompt. If the search found no lyrics, omit `--lyrics-file` to transcribe directly from the recording. For an unsupported format or a request over 20 MB, make a smaller MP3 copy of the full recording with the same timeline.
3. **Verify and save `source.srt`.** Listen through the recording and check all sung lyrics, repeats, variant lines, `[unclear]` markers and cue timing. The performance determines the final words and timing. Use the [optional timing audit](LYRIC_V2.md) for doubtful boundaries, then listen to the result. Save the reviewed SRT at the manifest's `source` path. Reuse an existing source track once verified against the same performance.

If the timing drifts or a cue extends beyond the recording, audit shorter overlapping clips and add each clip's start offset before comparing and merging cues. If words or a dense passage remain uncertain after checking the reference and the recording, consider another pass with `--thinking-level high --live` on the relevant excerpt and save it to a new draft path. Compare the result against the recording and note the level and the remaining uncertainties in the work log.

```bash
python song_subtitler/transcribe_song.py --audio output/songs/demo/inputs/original.mp3 --lyrics-file output/songs/demo/inputs/reference.txt --output output/songs/demo/.tmp/source.draft.srt --live
```

## Translation and timing

1. **Translate text once.** `python song_subtitler/produce_song.py output/songs/demo/song.json translate` previews a request. Add `--live` for one authorized text-only Argon/Medium call. Use `--model` for an explicit Gemini model override. If an idiom or difficult stanza remains unresolved, consider `translate --thinking-level high --live` for a separate draft. Optional `context` gives a local notes file. The `.review.json` sidecar contains the model's original cues and review notes and can be passed back with `--response-file` to reproduce the unedited SRT offline. Keep the final edited SRT for exact revisions and rerenders. Preserve meaning, imagery and voice. Favor natural Hebrew, especially from Yiddish. Read the Hebrew on its own and then check it against the original. Rhyme only when the source rhymes and a natural equivalent works.
2. **Pair and review.** Match IDs and timestamps; one row per language, one centered Hebrew-styled row only when both display texts are identical. Keep both SRTs. If a cue is too wide, shorten faithfully or split at sung phrase boundaries. Review changed/split cues with their neighbors for semantic alignment; correct anchors alone are not enough. Review `unreviewed_phrase_pairs`, listen to estimated timings, and use `split_pair.py --require-phrase-pairs` for final splits.
3. **Check both tracks.** Run `python song_subtitler/produce_song.py output/songs/demo/song.json check` for layout, pacing, shared cues and punctuation flags. End plain cues without a comma or period, including before a closing quote. Keep meaningful internal marks and real questions/exclamations; align emphasis across languages without copying syntax. No ellipses for ordinary cue breaks. See [Netflix’s Hebrew lyric guidance](https://partnerhelp.netflixstudios.com/hc/en-us/articles/220636427-Hebrew-Timed-Text-Style-Guide).

## Artwork

### Select an art profile

Use the user's current art direction and any profile they name. Otherwise read the repo's [ART_PROFILE.md](ART_PROFILE.md). A user can point to another profile or override a few choices in the brief, without changing this workflow or the skill. The art profile guides the agent; rendering parameters remain in `song_style.json`.

### Vary directions and references

Explore two or three distinct directions in the brief before generating the opener. Tie each to an identifiable detail or idea in the verified lyrics and vary both the color approach and the illustration technique, including its marks or texture. Choose one direction to develop. Keep the brief focused on the idea behind that direction, its distinguishing treatment, and where the real text needs to read. Let the image model invent the rest of the execution.

Draw references from different approved songs and treatments. Use two when available, each for a named feature such as visual hierarchy, title placement, or how the illustration fills the frame. Tell the image model which feature each reference illustrates, then let it develop the visual story for this song. A familiar form, palette, or medium can work when it serves the lyrics and belongs in the resulting composition. Rotate the sources and roles across songs. When several directions or references fit equally well, prefer an actual random draw from that shortlist, for example with `secrets.choice` in Python. Use a fresh random seed if the image tool exposes one, and record a seed only when reuse matters and the tool reports it. If the user or profile calls for a uniform batch, vary within that treatment.

### Generate and review

1. **Brief from the lyrics and actual title layout.** Start the artwork once the complete, verified source lyrics are ready. Read the full lyrics before selecting the visual direction. Compose the real title, credit, and branding on a plain 16:9 image with `opener_title.py` to see how much space the whole text block needs. Reserve that area plus visible breathing room in the image brief. If the automatic motion check selects an opening span, also leave a quiet area below the title for the dark audio indicator, centered at `(946, 552)` on a 1280×720 canvas. For a batch, compare a few distinct small samples first unless the selected profile calls for a deliberately uniform series.
2. **Generate and review the opener first.** Attach the selected references directly in the image tool. If only rendered videos are available, extract frames from their title cards. Generate clean, text-free 16:9 art with enough contrast for the actual title and brand ink. Add the real title, credit, and branding in code, then compare the new title card at phone size with the references and recent openers when available. Check that the entire text block reads at a glance and that the illustration remains visibly connected across both halves. Reject a grayscale or near-monochrome opener, and one that leaves a blank half for text. If art intrudes behind the lettering, lower local detail or contrast while retaining readable type size. Judge originality across the whole composition and the idea from the lyrics. Keep a strong, readable design when a shared element fits its story. Revise when the combination of subject, arrangement, and treatment closely repeats an example or feels generic. Among viable candidates, prefer the one that best expresses the song and balances the frame. Keep the clean art for the accepted opener.
3. **Adapt the accepted opener into a caption background.** Attach that song’s clean opener art as the primary image. If helpful, choose secondary caption references from the wider pool to guide how much to quiet color, contrast, and texture behind the captions while preserving detail elsewhere. If needed, use caption-phase frames from finished videos where no cue is displayed. The accepted opener determines the subject, position, relative scale, crop, and visual identity. Compare the resulting 16:9 crops side by side. For a local correction, recover the original plate and edit the affected area. Crop out board gutters before using images from a multi-image board.
4. **Review the caption background with real type.** Check the widest line in each language, a short phrase and a shared single line where available. Keep the approved caption sizes. Start with clean art. If details compete with the lettering, use `"caption_blur": true`. The renderer measures the visible ink, adds soft margins and weights the treatment by local brightness. The rectangle in `style.panel` bounds the effect before feathering. Leave it large enough for the longest line. Check that artwork beside short lines stays clear. Avoid a second layer over a plate with blur already baked in.

Add titles and branding in code: `python song_subtitler/opener_title.py clean-art.png opener.json intro.jpg` (`title_lines`, `artist`, optional `style.opener`). To add only the lockup to a designed title card, use `opener_brand.py`.

## Render and sample

The standard Alef Bot end card uses the bundled piano cue with a 1.5 s half-cosine entrance and a 2 s exit. The renderer checks for audible signal in the encoded sponsor window. After any remux, run `python song_subtitler/produce_song.py path/to/song.json verify-audio` on the **delivery file** before upload. This detects a silent or missing bed. Listen from the final sung words through the last note to check the balance, especially where music overlaps. Preserve the final mix when replacing video. Copying an older full audio stream can erase the piano.

Use the same renderer for first exports and revisions. Preserve the verified SRT timing. If recovering audio from a finished MP4, account for any existing lead-in and sponsor so neither plays twice. Keep the shared `render_watch.py` caption path even when restoring the original audio or outro separately.

- **V24 text motion.** At 25 fps the default fade lasts at most 10 frames (400 ms), half the adjacent gap or one sixth of the cue, whichever is shortest. Ordinary fades need a gap of at least 9 frames (360 ms), a cue of at least one second and at least two fade frames. The first caption can ease in over up to four frames after the title dissolve. Keep adjacent lyrics sharp and never crossfade different words.
- **Backdrop motion.** Text and backing fade independently. Across cuts the backdrop expands before wider lettering arrives and contracts after it leaves. Gaps of up to two seconds bridge directly between local backgrounds. Longer pauses ease back to clean art. Keep the sponsor and instrumental artwork free of residual shading.
- **Check the encoded result.** The `caption_samples` section of `check` gives zero-based output frames and seconds, including the opening lead-in. Entries appear only when that situation exists. Inspect `narrowest` and `widest` at phone size. Play through `direct_cut`, `brief_gap` and the complete `fade_pair` (out, gap, in), starting and ending at least half a second outside each transition. Step through frames if the art flashes, text ghosts, or a pause looks abrupt. Compare a similar pause with an approved V24 export, e.g. “Tatty” around 00:38–00:40. Check a sustained instrumental break if present. Recheck after the final mux.

- **Opening and captions:** Under 3 seconds to the first lyric adds 5 seconds of silent opener (`style.short_intro.lead_in_ms: 0` disables). Only the rendered timeline shifts: audio, both cue tracks and musical windows stay together. The opener dissolves before the lyric; cue fades stay within the cues and are skipped at crowded edges. Adjust `style.caption_fades` for overrides.
- **Instrumental motion:** The existing bars appear automatically during audible gaps of at least five seconds in the verified subtitle timeline, including the opening and interludes. `check` reports the selected ranges in recording-relative seconds. The bars fade around true silence, the opening dissolve, and lyric edges. Listen to the selected ranges for speech or uncaptioned vocals. If needed, use `"instrumental_motion": {"intro": [[3.2, 19.5]]}` to override just the opening, or an interval list to specify all ranges. An empty list switches motion off. Mid-song bars use the caption artwork.
- **Ending:** The [local HTML sponsor](../assets/brand/alefbot-sponsor.html) runs 20 seconds including a muted 1.28-second dissolve, after the last cue and over at most the final 10 seconds of the original song. If the last cue ends within 2.5 seconds of the audio end or slightly beyond it, hold the clean art for about 1.5 silent seconds after both finish. No extra hold when there is already a longer musical tail. Override via `style.sponsor` (`post_song_pause_ms: 0` disables the hold). The default sponsor music is the bundled 20-second excerpt of [First Light Particles](../assets/brand/first-light-particles.LICENSE.md). It fades in and out at a low level, with extra attenuation while the original song is still playing. A manifest's `outro_audio` still selects a separate cue of up to five seconds after the song ends. Keep the stationary copy and right-side logo. Only the background waves move.

Run `check` before rendering and fix flagged widths by cue ID. Reuse the comparison samples when only one phase changes. `python song_subtitler/produce_song.py output/songs/demo/song.json render` rechecks and produces a versioned private MP4 without overwriting files. Chromium can be configured with `CHROMIUM_BIN` and the sponsor cache with `WATCHZEKAL_CACHE_DIR`. An explicit silent 1280×720, 25 fps `outro_video` matching the configured duration is supported. Sample the actual MP4 at the title dissolve, widest line in each language, one representative motion window and its edge, and the final transition. For audio changes, also sample the original tail, the beginning and the end of the sponsor cue.
