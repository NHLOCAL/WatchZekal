from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

from instrumental_motion import parse_intervals, check_intervals, motion_spans, prepare_overlay, silent_spans
from render_watch import Cue, frame_at

CUES = [Cue(1, 20000, 22100, "first"), Cue(2, 31500, 34000, "second")]


class InstrumentalMotionTest(unittest.TestCase):
    def test_require_sorted_bounded_windows(self):
        for invalid in ([[0, 4.99]], [[0, 91]], [[True, 20]], [[0, float("inf")]],
                        [[9, 18], [15, 30]], [[-1, 10]], [[1, 2, 3]], "8-18"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                parse_intervals(invalid)
        self.assertEqual(parse_intervals([[0, 5], [23.1, 31.4]]), [[0, 5], [23.1, 31.4]])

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

    def test_automatic_motion_uses_audible_gaps_and_stops_before_sponsor(self):
        with patch("instrumental_motion.silent_spans", return_value=[(0, 50), (175, 346), (900, 920)]):
            spans = motion_spans(Path("track.wav"), None, CUES, frame_at, 25, 1200, 1120, 30)
            self.assertEqual(spans, [(50, 175), (553, 788), (920, 1120)])

    def test_manual_intro_does_not_disable_middle_gaps(self):
        with patch("instrumental_motion.silent_spans", return_value=[]):
            spans = motion_spans(Path("track.wav"), {"intro": [[2, 11]]}, CUES, frame_at, 25, 925, None, 30)
            self.assertEqual(spans, [(50, 275), (553, 788)])
        self.assertEqual(motion_spans(Path("absent.wav"), [], CUES, frame_at, 25, 925, None, 30), [])

    def test_silence_markers_are_rounded_outward_and_closed_at_end(self):
        log = "silence_start: -0.02\nsilence_end: 1.23\nsilence_start: 2.19\n"
        with patch("instrumental_motion.subprocess.run") as ffmpeg:
            ffmpeg.return_value.stderr = log
            self.assertEqual(silent_spans(Path("track.wav"), 25, 90), [(0, 31), (54, 90)])
