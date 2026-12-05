import argparse
import json
from pathlib import Path
import tempfile
import unittest

from produce_song import commands, manifest, check

class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.file = self.root / "song.json"
        self.data = {"title":"Example","artist":"Example performer","audio":"song.wav",
                     "source":"source.srt","hebrew":"hebrew.srt","video":"out.mp4",
                     "intro_image":"card.png"}

    def load(self):
        self.file.write_text(json.dumps(self.data), encoding="utf-8")
        return manifest(self.file)

    def test_plan_is_offline_and_baked(self):
        translate, render = commands(self.load(), argparse.Namespace())
        self.assertIn("--dry-run", translate)
        self.assertNotIn("--run", translate)
        self.assertIn("--intro-baked", render)
        self.assertIn("--strict-two-lines", render)

    def test_live_explicit(self):
        translate, _ = commands(self.load(), argparse.Namespace(live=True))
        self.assertIn("--run", translate)
        self.assertIn("gemini-4-argon", translate)

    def test_paths_resolve_next_to_manifest(self):
        self.assertEqual(self.load()["source"], self.root / "source.srt")

    def test_refuses_overwritten_path(self):
        self.data["hebrew"] = "source.srt"
        with self.assertRaisesRegex(ValueError, "must be distinct"):
            self.load()

    def test_unsupported_field_is_rejected(self):
        self.data["gemini_key"] = "not-a-secret-test-fixture"
        with self.assertRaisesRegex(ValueError, "unsupported fields"):
            self.load()

    def test_rejects_mismatched_times_before_assets_needed(self):
        obj = self.load()
        obj["source"].write_text("1\n00:00:01,000 --> 00:00:02,000\nSome words\n")
        obj["hebrew"].write_text("1\n00:00:01,000 --> 00:00:02,100\nכמה מילים\n")
        with self.assertRaisesRegex(ValueError, "same ordered cue IDs"):
            check(obj)

if __name__ == "__main__":
    unittest.main()
