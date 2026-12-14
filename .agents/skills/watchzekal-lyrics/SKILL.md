---
name: watchzekal-lyrics
description: Use for producing, translating, illustrating, or reviewing WatchZekal lyric videos with paired source and Hebrew captions.
---

Use the [WatchZekal song workflow](../../../song_subtitler/SONG_PIPELINE.md) and resume from the latest verified local inputs. Open the sections that apply to the requested work:

- [Song workspace](../../../song_subtitler/SONG_PIPELINE.md#song-workspace) defines where to put drafts and deliverables, how to record progress, and what to clean up.
- [Source transcription](../../../song_subtitler/SONG_PIPELINE.md#source-transcription) covers searching for lyrics, drafting source captions with Gemini, and verifying them against the recording.
- [Translation and timing](../../../song_subtitler/SONG_PIPELINE.md#translation-and-timing) covers translating the verified source and reviewing the paired SRTs.
- [Artwork](../../../song_subtitler/SONG_PIPELINE.md#artwork) starts with complete, verified source lyrics. Create and review the opener first, then use its accepted clean art to develop the caption background.
- [Render and sample](../../../song_subtitler/SONG_PIPELINE.md#render-and-sample) covers checking and rendering a private MP4.
- For the standard Alef Bot ending, run `verify-audio` on the final MP4 after muxing and listen through the transition and piano fade before upload.

For every render, including a visual-only revision, use the shared renderer and its caption fades. Start from the clean caption art. When contrast needs help, enable `caption_blur` so the soft backdrop follows the measured lettering independently of text opacity. Avoid baking a fixed band into the art or swapping to a bare image between cues. Use `check` → `caption_samples` to inspect the encoded video through a short gap, a direct cut, both sides of a fade, and the narrowest and widest captions. Compare motion against approved V24 videos when revising transitions.

Reuse verified subtitles for visual revisions. For timing work, follow the [audio and SRT audit](../../../song_subtitler/LYRIC_V2.md#checking-a-finished-song) and apply reviewed boundaries to both tracks. Keep per-song inputs and outputs out of Git and obtain approval before publishing.
