from array import array
import math
import shutil
import subprocess
import unittest

from sponsor_fade import fade_frames, sponsor_audio_filter, sponsor_filter, verify_sponsor_audio


class SponsorFadeTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("ffmpeg"), "requires FFmpeg")
    def test_check_decodes_sponsor_instead_of_preceding_song(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "mix.m4a"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=d=2",
                            "-af", "apad=pad_dur=2", str(path)], check=True)
            verify_sponsor_audio(path, 0, 2)
            with self.assertRaisesRegex(ValueError, "silent"):
                verify_sponsor_audio(path, 2, 2)

    def test_sponsor_fade_is_bounded_by_duration(self):
        self.assertEqual(fade_frames(10,720,25),18)
        self.assertEqual(fade_frames(10,0,25),0)
        self.assertEqual(fade_frames(1,1600,25),24)

    @unittest.skipUnless(shutil.which("ffmpeg"), "requires FFmpeg")
    def test_background_gradually_becomes_card_without_losing_frames(self):
        graph=sponsor_filter(0,1,25,backdrop_index=1,fade_count=18)
        raw=subprocess.check_output(["ffmpeg","-v","error","-f","lavfi","-i","color=white:s=32x32:r=25:d=1",
                                     "-f","lavfi","-i","color=black:s=32x32:r=25:d=1",
                                     "-filter_complex_threads","1","-filter_complex",graph,"-map","[sponsor]",
                                     "-pix_fmt","gray","-f","rawvideo","-"])
        self.assertEqual(len(raw),25*32*32)
        values=raw[::32*32]
        self.assertLess(values[0],10)
        self.assertTrue(100<values[9]<155)
        self.assertGreater(values[18],240)
        self.assertEqual(values[18:],bytes([255])*7)

    @unittest.skipUnless(shutil.which("ffmpeg"), "requires FFmpeg")
    def test_muted_grade_holds_dark_ink_and_reduces_the_light_end(self):
        def luma(color):
            graph=sponsor_filter(0,1,25,tone="muted")
            raw=subprocess.check_output(["ffmpeg","-v","error","-f","lavfi","-i",
                                         f"color={color}:s=32x32:r=25:d=1",
                                         "-filter_complex_threads","1","-filter_complex",graph,
                                         "-map","[sponsor]","-frames:v","1","-pix_fmt","gray","-f","rawvideo","-"])
            return raw[0]
        self.assertLess(luma("black"), 5)
        self.assertTrue(207 < luma("white") < 231)

    @unittest.skipUnless(shutil.which("ffmpeg"), "requires FFmpeg")
    def test_sponsor_music_fades_and_stays_behind_the_original_song(self):
        graph = sponsor_audio_filter(2, start=50, duration=500, lead_ms=0, fps=25,
                                     fades=(1.5, 2.0), overlap_seconds=2)
        raw = subprocess.check_output([
            "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=16x16:d=1",
            "-f", "lavfi", "-i", "sine=frequency=250:d=4",
            "-f", "lavfi", "-i", "sine=frequency=650:d=20",
            "-filter_complex_threads", "1", "-filter_complex", graph, "-map", "[a]",
            "-t", "22", "-ar", "8000", "-f", "s16le", "-",
        ])
        pcm = array("h", raw)
        self.assertEqual(len(pcm), 22 * 8000)

        def tone_amplitude(hz, seconds):
            start = round(seconds * 8000)
            window = pcm[start:start + 2000]
            step = 2 * math.pi * hz / 8000
            sin = sum(value * math.sin(i * step) for i, value in enumerate(window))
            cos = sum(value * math.cos(i * step) for i, value in enumerate(window))
            return 2 * math.hypot(sin, cos) / len(window)

        self.assertAlmostEqual(tone_amplitude(250, 1), tone_amplitude(250, 3.5), delta=5)
        full_bed = tone_amplitude(650, 6)
        self.assertGreater(full_bed, 1000)
        self.assertLess(tone_amplitude(650, 3.5), full_bed * 0.30)
        self.assertLess(tone_amplitude(650, 2), full_bed * 0.05)
        self.assertLess(tone_amplitude(650, 21.75), full_bed * 0.10)
