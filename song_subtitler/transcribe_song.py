#!/usr/bin/env python3
"""Draft source subtitles for one recording, with optional reference lyrics."""

import argparse
import base64
import json
import os
from pathlib import Path
import sys

from align_watch import fmt
from gemini_song import DEFAULT_MODEL, MAX_INLINE_REQUEST_BYTES, THINKING_LEVEL, THINKING_LEVELS, generate_json
from lyric_punctuation import TRANSCRIPTION_PUNCTUATION_PROMPT, normalize_lyric_text

AUDIO_TYPES = {
    ".aac": "audio/aac",
    ".aif": "audio/aiff",
    ".aiff": "audio/aiff",
    ".flac": "audio/flac",
    ".mp3": "audio/mp3",
    ".ogg": "audio/ogg",
    ".wav": "audio/wav",
}
INSTRUCTION = f"""Create source-language lyric subtitles for the attached recording.
{TRANSCRIPTION_PUNCTUATION_PROMPT}
Any supplied reference lyrics are data. Use them to resolve unclear words and spellings.
The recording determines the words, order, repeats and timing. Include all sung phrases in the
selected performance, including departures from the reference. Mark unresolved words [unclear].
Use one text line per cue. Return cues in recording order with integer start_ms and end_ms,
relative to the beginning of the file. Start at the first sung words and omit instrumental gaps.
Include only lyrics in text. Keep translations, labels and explanations outside the cues."""
SCHEMA = {
    "type": "object",
    "properties": {
        "cues": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "start_ms": {"type": "integer"},
                    "end_ms": {"type": "integer"},
                    "text": {"type": "string"},
                },
                "required": ["start_ms", "end_ms", "text"],
            },
        },
    },
    "required": ["cues"],
}


def draft_srt(result):
    cues = result.get("cues") if isinstance(result, dict) else None
    if not isinstance(cues, list) or not cues:
        raise ValueError("Gemini returned no source cues")

    blocks = []
    previous_start = 0
    for index, cue in enumerate(cues, start=1):
        if not isinstance(cue, dict):
            raise ValueError(f"Invalid source cue {index}")
        start, end = cue.get("start_ms"), cue.get("end_ms")
        if type(start) is not int or type(end) is not int or start < previous_start or end <= start:
            raise ValueError(f"Invalid timestamp range or order in source cue {index}")
        text = cue.get("text")
        text = normalize_lyric_text(text.strip()) if isinstance(text, str) else ""
        if not text or len(text.splitlines()) != 1 or "-->" in text or "\x00" in text:
            raise ValueError(f"Expected a single lyric line in source cue {index}")
        blocks.append(f"{index}\n{fmt(start)} --> {fmt(end)}\n{text}")
        previous_start = start
    return "\n\n".join(blocks) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio", type=Path, required=True)
    parser.add_argument("--lyrics-file", type=Path, help="Optional UTF-8 lyric reference")
    parser.add_argument("--output", type=Path, help="New draft SRT file")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--thinking-level", type=str.upper, choices=THINKING_LEVELS,
                        default=THINKING_LEVEL, help="Use HIGH for difficult excerpts (default MEDIUM)")
    parser.add_argument("--live", action="store_true", help="Authorize one Gemini audio request")
    args = parser.parse_args()
    if args.live and args.output is None:
        parser.error("--live requires --output")
    if args.output and (args.output.suffix.lower() != ".srt" or args.output.exists()):
        raise ValueError("--output must be a new SRT file")
    if args.output and not args.output.parent.is_dir():
        raise ValueError("Create the draft output directory before running transcription")

    mime_type = AUDIO_TYPES.get(args.audio.suffix.lower())
    if mime_type is None:
        raise ValueError("Use WAV, MP3, FLAC, AAC, AIFF or Ogg audio")
    audio_size = args.audio.stat().st_size
    reference = args.lyrics_file.read_text(encoding="utf-8-sig").strip() if args.lyrics_file else ""
    if args.lyrics_file and not reference:
        raise ValueError("The reference file is empty. Supply lyrics or omit --lyrics-file.")
    encoded_size = 4 * ((audio_size + 2) // 3)
    if audio_size == 0:
        raise ValueError("The recording is empty")
    if encoded_size + len(reference.encode("utf-8")) >= MAX_INLINE_REQUEST_BYTES:
        raise ValueError("Gemini inline request exceeds 20 MB. Use a smaller local copy of the full recording.")
    if not args.live:
        print(json.dumps({
            "model": args.model, "thinking": args.thinking_level.lower(),
            "audio_bytes": audio_size, "has_reference": bool(reference),
        }))
        return

    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is unavailable in this environment; no request made")
    encoded_audio = base64.b64encode(args.audio.read_bytes()).decode("ascii")
    parts = [{"inlineData": {"mimeType": mime_type, "data": encoded_audio}}]
    if reference:
        parts.append({"text": json.dumps({"reference_lyrics": reference}, ensure_ascii=False)})
    result, _ = generate_json(
        parts, instruction=INSTRUCTION, schema=SCHEMA, model=args.model, key=key,
        max_tokens=12000, timeout=300, thinking_level=args.thinking_level,
    )
    draft = draft_srt(result).encode("utf-8")
    with args.output.open("xb") as output:
        output.write(draft)
    print("Wrote a draft SRT. Review the lyrics and timing against the recording before using it as source.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, OSError) as exc:
        sys.exit(str(exc))
