"""Conservative punctuation shared by lyric production, checks and exports."""
import re

PUNCTUATION_PROMPT = """Use light punctuation for sung lyrics. End a subtitle with no punctuation by default. Never put a comma or period at the end of a cue, including immediately before closing quotes or parentheses. Use a question mark for a real question and an exclamation mark sparingly for genuine emphasis. Use internal commas only where they clarify syntax or address. Do not mark an ordinary cue split with an ellipsis, dash or other continuation sign. Preserve apostrophes, contractions, geresh/gershayim and punctuation inside names or terms. Do not add music-note symbols or quote marks merely to indicate singing."""

TRANSCRIPTION_PUNCTUATION_PROMPT = (
    "Transcribe what is sung in the original language, retaining meaningful repetition. "
    "Put cue boundaries at natural sung phrases. Write embedded Hebrew terms in readable "
    "Latin-script phonetics when the surrounding passage is English; keep genuine language switches "
    "in their original script. " + PUNCTUATION_PROMPT
)

# Handle punctuation before a closing quote/bracket or direction mark without deleting it.
_CLOSERS = "\\s\\x22'’”»›״׳)\\]}\u200e\u200f\u202c\u2069"
_END = re.compile(r"[,.:;…\uff0c\uff0e\uff1a\uff1b\u060c\u061b\u06d4\u3001\u3002](?=[" + _CLOSERS + r"]*$)")
_EMOTION = re.compile(r"[!?\u061f\uff01\uff1f]+(?=[" + _CLOSERS + r"]*$)")


def normalize_lyric_text(text):
    """Clean each subtitle row without changing punctuation inside the phrase."""
    clean = []
    for line in text.splitlines():
        # Remove successive terminal marks, even around nested closing punctuation.
        previous = None
        while previous != line:
            previous = line
            line = _END.sub("", line).rstrip()
        clean.append(line)
    return "\n".join(clean)


def cue_tone(text):
    """Return whether the cue ends as a question or emphatic statement."""
    tone = _EMOTION.search(text.translate(str.maketrans("؟！？", "?!?")))
    return "".join(mark for mark in "?!" if tone and mark in tone[0])


if __name__ == "__main__":
    # Reuse the production rules in a Gemini audio transcription step, without calling it.
    print(TRANSCRIPTION_PUNCTUATION_PROMPT)
