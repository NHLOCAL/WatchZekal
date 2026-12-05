import unittest

from render_watch import Cue, intro_lead_in, outro_timing, timeline
from song_style import load_style


class VideoTimingTests(unittest.TestCase):
    def test_short_intro_and_normal_intro(self):
        intro = load_style()["short_intro"]
        self.assertEqual(intro_lead_in([Cue(1, 200, 2200, "test")], intro), 125)
        self.assertEqual(intro_lead_in([Cue(1, 2999, 4000, "test")], intro), 125)
        self.assertEqual(intro_lead_in([Cue(1, 3000, 4000, "test")], intro), 0)
        self.assertEqual(intro_lead_in([Cue(1, 200, 2200, "test")], intro | {"lead_in_ms": 0}), 0)
        self.assertEqual(timeline([Cue(1, 5200, 7200, "test")], 180), [("intro", 130), ("cue_1", 50)])

    def test_long_sponsor_preserves_song_closing_position(self):
        sponsor = load_style()["sponsor"]
        for cue_end, start in ((20_000, 750), (37_000, 925)):
            with self.subTest(cue_end=cue_end):
                expected = outro_timing([Cue(1, 1000, cue_end, "test")], 1000, 10)
                actual = outro_timing([Cue(1, 1000, cue_end, "test")], 1000, sponsor["seconds"],
                                      max_audio_overlap=sponsor["audio_overlap_seconds"])
                self.assertEqual(actual, (expected[0], start + 500))

    def test_silent_hold_only_when_last_lyric_is_close_to_audio_end(self):
        sponsor = load_style()["sponsor"]
        args = {
            "max_audio_overlap": sponsor["audio_overlap_seconds"],
            "near_end_threshold_ms": sponsor["near_end_threshold_ms"],
            "post_song_pause_ms": sponsor["post_song_pause_ms"],
        }
        def timing(last):
            return outro_timing([Cue(1, 1000, last, "test")], 250, sponsor["seconds"], **args)
        self.assertEqual(timing(7_500), (288, 788))  # Inclusive 2.5-second threshold.
        self.assertEqual(timing(7_499), (188, 688))  # No need to add a silent hold.
        self.assertEqual(timing(10_000), (288, 788))
        self.assertEqual(timing(10_160), (292, 792))  # Respect a slightly late cue.
        self.assertEqual(outro_timing([Cue(1, 1000, 10_000, "test")], 250, 20,
                                      **(args | {"post_song_pause_ms": 0})), (250, 750))
