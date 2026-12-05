---
name: watchzekal-lyrics
description: Prepare or review WatchZekal bilingual song subtitles, Hebrew rhyme, mobile typography and private renders. Use for songs, not speech transcripts or automatic publishing.
---

# WatchZekal song subtitles

- Resolve the exact artist, performance and edit first. For a live or bilingual version, do not treat verses of a different version as omissions. Prefer artist lyrics and the correct booklet. Log uncertain words by cue; fix important meaning changes before adapting.
- If transcription is needed, use one audio pass. Start with the current Alef Bot Premium model and thinking defaults (verify in its repository; Argon/Medium when available). Don't launch a second audio translation for a text-editing problem.
- Run a short text-only pilot, then one bounded pass per song with the approved Gemini credential. Use `song_subtitler/rhyme_text.py --dry-run` before `--run`. Never log the credential or place it in tracked files. No unapproved fallback model or repeated paid runs. Prefer reviewed lines over model-inferred source words.
- In English source passages, write embedded Hebrew terms in readable Latin-script transliteration that matches the recorded pronunciation. Use the same spelling for the same pronunciation throughout. Keep actual switches into Hebrew or Yiddish in their own script. The Hebrew translation stays in Hebrew.
- Hebrew should read naturally and preserve who acts, what happens and the images. Do not add a rhyme requirement to an unrhymed source stanza. Where the source rhymes, preserve a meaningful rhyme or hook only if it reads naturally and does not change the meaning. Judge rhyme by ear, not by shared suffixes; do not insert filler. Broadcast subtitles do not have to fit a singable Hebrew meter unless specifically requested.
- Both languages must use the exact same cue IDs and timestamps. Prefer one visible row each. Break on a sung phrase or grammatical clause, not inside a name, construct chain, or preposition-object pair. Review more than 17 Hebrew characters/s, more than 25 total/s, or a cue outside 1.2–7 s; these are triage settings, not hard style law. Confirm timing against audio for flagged edits.
- Use `render_watch.py --theme halo` for the default v2 look, or `folio` when a low-key inset improves contrast. Compare caption frames at 360 px, especially with two lines and mixed script. Validate audio duration and cue bounds. Keep thumbnails and title screens separate from subtitle layout.
- Keep audio, lyric references, transcripts and videos private unless the user specifically requests a verified publication route. No automatic retry, key creation, paid purchase, rights assumption, YouTube upload, or branch merge.

See `song_subtitler/LYRIC_V2.md` for commands and QA.
