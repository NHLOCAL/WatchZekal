import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from lyric_style import background
from produce_song import commands, manifest
from render_watch import ASSETS, Cue, Renderer, outro_timing, prepare_outro, timeline
from PIL import Image


class OutroTest(unittest.TestCase):
    def setUp(self):
        self.cues = [Cue(1, 200, 2010, "source"), Cue(2, 500, 1400, "overlap")]

    def test_credit_eases_in_then_holds_unmodified(self):
        with TemporaryDirectory() as d:
            base = Path(d)
            art = base / "credit.png"
            card = Image.new("RGB", (1280, 720), "#F1ECD2")
            card.paste("#202020", (600, 300, 680, 420))
            card.save(art)
            seq = prepare_outro(base, art, 88)
            self.assertEqual(len(seq), 16)
            self.assertEqual(seq[-1], ("outro", 73))
            self.assertEqual(sum(frames for _, frames in seq), 88)
            red = []
            for key, _ in seq:
                with Image.open(base / (key + ".png")) as frame:
                    red.append(frame.getpixel((640, 360))[0])
            self.assertEqual((red[0], red[-1]), (241, 32))
            self.assertTrue(all(left >= right for left, right in zip(red, red[1:])))
            self.assertGreater(red[0] - red[8], red[0] - red[7])
            self.assertGreater(red[7] - red[8], red[0] - red[1])

    def test_long_tail_uses_only_last_card_frames(self):
        self.assertEqual(outro_timing(self.cues, 250, 3.5), (162, 250))
        frames = dict(timeline(self.cues, 250, 162))
        self.assertEqual(frames["outro"], 88)
        self.assertGreater(frames["blank"], 0)

    def test_short_tail_extends_only_shortfall_after_latest_end(self):
        start, total = outro_timing(self.cues, 100, 3.5)
        self.assertEqual((start, total), (51, 139))
        original = timeline(self.cues, 100)
        self.assertEqual(timeline(self.cues, total, start)[:-1], original[:-1])
        self.assertEqual(timeline(self.cues, total, start)[-1], ("outro", 88))

    def test_night_is_flat_charcoal_without_divider_or_motif(self):
        img = background("night", "teal", (180, 90), motif="rings")
        self.assertEqual(img.getextrema(), ((32, 32), (29, 29), (28, 28)))

    def test_prepared_caption_art_does_not_change_intro(self):
        with TemporaryDirectory() as d:
            base = Path(d)
            art = base / "dark.png"
            Image.new("RGB", (1280, 720), "#1D2E2F").save(art)
            baseline = Renderer(ASSETS, base, theme="night")
            custom = Renderer(ASSETS, base, theme="night", caption_image=art, caption_blur=True)
            self.assertEqual(custom.intro_bg.tobytes(), baseline.intro_bg.tobytes())
            self.assertEqual(custom.sub_bg.getextrema(), ((29,29),(46,46),(47,47)))
            custom.frame("cue_1", "שלום", "שלום")
            left, top, right, bottom = custom.backdrop.bounds["cue_1"]
            self.assertLess(right - left, 300)
            self.assertAlmostEqual((top + bottom) / 2, 361, delta=4)

    def test_manifest_options_and_validation(self):
        from unittest.mock import patch
        with TemporaryDirectory() as d, patch("produce_song.DEFAULT_SPONSOR_HTML", Path(d) / "default.html"):
            src = Path(d) / "manifest.json"
            base = dict(title="Synthetic", artist="Artist", audio="a.wav", source="s.srt",
                        hebrew="h.srt", video="out.mp4", theme="night")
            src.write_text(json.dumps(base), encoding="utf-8")
            self.assertNotIn("--outro-image", commands(manifest(src), SimpleNamespace())[1])
            base["outro_image"] = "credit.png"
            base["outro_seconds"] = 2.5
            base["caption_image"] = "caption.jpg"
            src.write_text(json.dumps(base), encoding="utf-8")
            cmd = commands(manifest(src), SimpleNamespace())[1]
            self.assertEqual(cmd[cmd.index("--outro-image")+1], str(Path(d) / "credit.png"))
            self.assertEqual(cmd[cmd.index("--outro-seconds")+1], "2.5")
            self.assertEqual(cmd[cmd.index("--caption-image")+1], str(Path(d) / "caption.jpg"))
            del base["outro_image"]
            src.write_text(json.dumps(base), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "requires an outro asset"):
                manifest(src)
            default = Path(d) / "default.html"
            del base["outro_seconds"]
            src.write_text(json.dumps(base), encoding="utf-8")
            default.touch()
            self.assertTrue(manifest(src)["outro_html"])


if __name__ == "__main__":
    unittest.main()
