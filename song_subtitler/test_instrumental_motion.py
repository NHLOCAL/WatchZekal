from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

from instrumental_motion import parse_intervals, check_intervals, prepare_overlay
from render_watch import Cue, frame_at

CUES = [Cue(1, 20000, 22100, "first"), Cue(2, 31500, 34000, "second")]


class InstrumentalMotionTest(unittest.TestCase):
    def test_require_sorted_bounded_windows(self):
        for invalid in ([[0, 7]], [[0, 91]], [[True, 20]], [[0, float("inf")]],
                        [[9, 18], [15, 30]], [[-1, 10]], [[1, 2, 3]], "8-18"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                parse_intervals(invalid)
        self.assertEqual(parse_intervals([[0, 8], [23.1, 31.4]]), [[0, 8], [23.1, 31.4]])

    def test_allow_intro_and_blank_mid_song_not_lyrics_or_sponsor(self):
        self.assertEqual(check_intervals([[0, 8], [22.2, 30.6]], CUES, frame_at),
                         [(0, 200), (555, 765)])
        with self.assertRaisesRegex(ValueError, "subtitle"):
            check_intervals([[16, 25]], CUES, frame_at)
        with self.assertRaisesRegex(ValueError, "sponsor"):
            check_intervals([[35, 44]], CUES, frame_at, audio_end=1300, outro_start=1000)

    def test_overlay_is_sparse_and_fades_without_changing_cues(self):
        with TemporaryDirectory() as tmp, patch("instrumental_motion._levels") as levels:
            levels.return_value = [0.65] * 50
            path = prepare_overlay(Path(tmp), Path("track.m4a"), [(50, 100)], 20, 25, 140)
            manifest = path.read_text()
            self.assertTrue(manifest.startswith("ffconcat version 1.0\nfile clear.png\nduration 2.00"))
            self.assertTrue(manifest.endswith("file clear.png\nduration 1.60\nfile clear.png\n"))
            with Image.open(path.parent / "cue-00000050.png") as im:
                self.assertIsNone(im.getchannel("A").getbbox())
            with Image.open(path.parent / "cue-00000075.png") as im:
                self.assertEqual(im.size, (342, 108))
                self.assertIsNotNone(im.getchannel("A").getbbox())
