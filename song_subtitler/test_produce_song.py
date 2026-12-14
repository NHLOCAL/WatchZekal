import argparse
import json
from pathlib import Path
import tempfile
import unittest

from produce_song import caption_samples, commands, manifest, check

class PipelineTests(unittest.TestCase):
    def test_caption_samples_follow_rendered_frames(self):
        seq = [("intro", 125), ("cue_1", 60), ("cue_2", 60), ("blank", 6),
               ("cue_3", 60), ("blank", 25), ("cue_4", 30)]
        samples = caption_samples(seq, {1: 500, 2: 900, 3: 210, 4: 600},
                                  {"max_ms": 400, "min_gap_ms": 360}, 25)
        self.assertEqual(samples["direct_cut"]["frame"], 185)
        self.assertEqual(samples["brief_gap"]["frame"], 245)
        self.assertEqual(samples["narrowest"]["frame"], 281)
        self.assertEqual(samples["widest"]["cue"], 2)
        self.assertEqual(samples["fade_pair"], dict(cue=3, frame=301, seconds=12.04,
                                                   out_frames=10, gap_frames=25, next_cue=4, in_frames=5))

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
