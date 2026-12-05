from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lyric_punctuation import cue_tone, normalize_lyric_text, TRANSCRIPTION_PUNCTUATION_PROMPT
from render_watch import read_srt
from rhyme_text import EDITORIAL, validate
from split_pair import write_srt, Cue


class LyricPunctuationTest(unittest.TestCase):
    def test_strips_only_lyric_endings(self):
        cases = {
            "Wait, my friend,": "Wait, my friend",
            '“He said so.”': '“He said so”',
            '“Are you ready?”': '“Are you ready?”',
            "Wow!,": "Wow!",
            'גרש ׳,\u200f': 'גרש ׳\u200f',
            "ה׳, וגם רש״י.": "ה׳, וגם רש״י",
            "דוגמה…": "דוגמה",
            "Dr. Jones.\nAre you OK?": "Dr. Jones\nAre you OK?",
            "He had 3.5": "He had 3.5",
        }
        for raw, want in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(normalize_lyric_text(raw), want)
                self.assertEqual(normalize_lyric_text(want), want)

    def test_renderer_reads_lyrics_without_touching_original_srt(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "raw.srt"
            original = "1\n00:00:01,000 --> 00:00:02,000\nAre you here?\n\n2\n00:00:02,000 --> 00:00:03,000\nYes.\n"
            p.write_text(original, encoding="utf-8")
            self.assertEqual([x.text for x in read_srt(p)], ["Are you here?", "Yes."])
            self.assertEqual([x.text for x in read_srt(p, lyric_punctuation=True)], ["Are you here?", "Yes"])
            self.assertEqual(p.read_text(encoding="utf-8"), original)

    def test_export_and_model_validation_share_rules(self):
        cue = Cue(1, 1000, 2000, "הנה זה,")
        self.assertTrue(write_srt([cue]).endswith("\nהנה זה\n"))
        self.assertEqual(validate({"cues": [{"id": 1, "hebrew": cue.text}]}, [cue])[0], {1: "הנה זה"})
        self.assertIn("Never put a comma or period", EDITORIAL)
        self.assertIn("Never put a comma or period", TRANSCRIPTION_PUNCTUATION_PROMPT)

    def test_tone_ignores_wrappers_but_not_intent(self):
        self.assertEqual(cue_tone('“Really?!”'), cue_tone('באמת!?'))
        self.assertEqual(cue_tone("האמנם?\u200f"), "?")
        self.assertEqual(cue_tone("There, really."), "")
        self.assertEqual(cue_tone("באמת!"), "!")
