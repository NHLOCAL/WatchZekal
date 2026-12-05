import shutil
import subprocess
import unittest

from sponsor_fade import fade_frames, sponsor_filter


class SponsorFadeTest(unittest.TestCase):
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
