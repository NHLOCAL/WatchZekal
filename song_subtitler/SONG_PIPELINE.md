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

1. **Find the source lyrics.** Before transcribing a new song, search the web for the full lyrics. Use the title, performer, and recording version to identify the closest match. Prefer an authorized source when available.
2. **Transcribe and verify the recording.** Include the lyrics you find in the model's request alongside the recording so the model can use them as a reference during transcription. If you find no lyrics online, use the model to transcribe directly from the recording. Listen through the recording in both cases and verify that the transcript covers all sung lyrics, including repeats, variant lines, and uncertain words. Follow the selected performance when it differs from the reference. In English passages transliterate embedded Hebrew terms into Latin letters as sung. Keep genuine language switches in their original script. Set the first cue at the first sung words. For timing uncertainty, use the [optional timing audit](LYRIC_V2.md), then listen to the result. For audio transcription prompts, `python song_subtitler/lyric_punctuation.py` prints reusable instructions offline.
3. **Translate text once.** `python song_subtitler/produce_song.py song.json translate` previews a request. Add `--live` for one authorized text-only Argon/Medium call, or `--response-file reviewed.json` to reuse a response offline. Optional `context` gives a local notes file. Preserve meaning, imagery and voice; favor natural Hebrew over calques, especially from Yiddish. Read the Hebrew on its own and then check it against the original. Rhyme only when the source rhymes and a natural equivalent works.
4. **Pair and review.** Match IDs and timestamps; one row per language, one centered Hebrew-styled row only when both display texts are identical. Keep both SRTs. If a cue is too wide, shorten faithfully or split at sung phrase boundaries. Review changed/split cues with their neighbors for semantic alignment; correct anchors alone are not enough. Review `unreviewed_phrase_pairs`, listen to estimated timings, and use `split_pair.py --require-phrase-pairs` for final splits.
5. **Check both tracks.** Run `python song_subtitler/produce_song.py song.json check` for layout, pacing, shared cues and punctuation flags. End plain cues without a comma or period, including before a closing quote. Keep meaningful internal marks and real questions/exclamations; align emphasis across languages without copying syntax. No ellipses for ordinary cue breaks. See [Netflix’s Hebrew lyric guidance](https://partnerhelp.netflixstudios.com/hc/en-us/articles/220636427-Hebrew-Timed-Text-Style-Guide).

## Artwork

### Select an art profile

Use the user's current art direction and any profile they name. Otherwise read the repo's [ART_PROFILE.md](ART_PROFILE.md). A user can point to another profile or override a few choices in the brief, without changing this workflow or the skill. The art profile guides the agent; rendering parameters remain in `song_style.json`.

### Generate and review

1. **Brief from the lyrics.** Start the artwork once the complete, verified source lyrics are ready. Read the full lyrics, choose an identifiable moment or image, then decide the medium, palette, and brightness from the selected profile. Describe the composition and light. For a batch, compare a few distinct small samples first unless the selected profile calls for a deliberately uniform series.
2. **Generate and review the opener first.** Attach two relevant approved opener images directly to the image tool when available. If only rendered videos are available, extract frames from their title cards. Give each reference one role, such as print texture or how shapes flow into the title area. Specify an original scene, medium, palette, and layout. Generate clean, text-free 16:9 art with enough contrast for the actual title and brand ink. Add the real title, credit, and branding in code, then compare the new title card at phone size alongside two or three comparable approved openers when available. Check the lettering and make sure the motif, medium, palette, or brightness distinguishes the song within the series. Select and keep the clean art for the accepted opener before generating the caption background.
3. **Adapt the accepted opener into a caption background.** Attach that song’s clean opener art as the primary image and approved caption backgrounds from comparable songs as secondary references when available. If needed, use caption-phase frames from finished videos where no cue is displayed. The opener determines the subject, position, relative scale, crop, and visual identity. Use the secondary images to guide how much to quiet color, contrast, and texture where the captions sit while preserving detail elsewhere. Compare the resulting 16:9 crops side by side. For a local correction, recover the original plate and edit the affected area. Crop out board gutters before using images from a multi-image board.
4. **Review the caption background with real type.** Check the cues with the widest rendered source and Hebrew lines on the new plate. If the widest lines occur in different cues, check both. If image detail still competes with the text, use `"caption_blur": true` for one feathered local backdrop and tune `style.panel` only if needed. Keep the approved caption sizes.

Add titles and branding in code: `python song_subtitler/opener_title.py clean-art.png opener.json intro.jpg` (`title_lines`, `artist`, optional `style.opener`). To add only the lockup to a designed title card, use `opener_brand.py`.

## Render and sample

- **Opening and captions:** Under 3 seconds to the first lyric adds 5 seconds of silent opener (`style.short_intro.lead_in_ms: 0` disables). Only the rendered timeline shifts: audio, both cue tracks and musical windows stay together. The opener dissolves before the lyric; cue fades stay within the cues and are skipped at crowded edges. Adjust `style.caption_fades` for overrides.
- **Instrumental motion:** Optional `"instrumental_motion": [[12.0, 25.0]]` uses recording-relative seconds and requires listening to each ≥8-second range; a subtitle gap alone isn’t evidence. No overlap with words or sponsor. Use the existing artwork mid-song, not a second title card.
- **Ending:** The [local HTML sponsor](../assets/brand/alefbot-sponsor.html) runs 20 seconds including a muted 1.28-second dissolve, after the last cue and over at most the final 10 seconds of audio. If the last cue ends within 2.5 seconds of the audio end or slightly beyond it, hold the clean art for about 1.5 silent seconds after both finish. No extra hold when there is already a longer musical tail. Override via `style.sponsor` (`post_song_pause_ms: 0` disables the hold). Keep the stationary copy and right-side logo; only the background waves move.

`python song_subtitler/produce_song.py song.json render` rechecks and produces a versioned private MP4 without overwriting files. The first HTML sponsor render needs Node.js 22+ and Chromium (`CHROMIUM_BIN`); later renders use the local cache (`WATCHZEKAL_CACHE_DIR`). An explicit silent 1280×720, 25 fps `outro_video` matching the configured duration is supported. Sample the title dissolve, long and changed cues, any art overlap and the final transition in the actual MP4; don’t inspect every frame.
