from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from caption_fades import plan_edges, render_edges

PROFILE = {"max_ms": 320, "min_gap_ms": 360}


class CaptionFadesTest(unittest.TestCase):
    def test_pacing_keeps_dense_cues_and_short_reads_sharp(self):
        sequence = [("intro", 50), ("cue_1", 30), ("blank", 3), ("cue_2", 75),
                    ("blank", 28), ("cue_3", 19), ("cue_4", 75), ("blank", 28),
                    ("cue_5", 75), ("outro", 250)]
        self.assertEqual(list(plan_edges(sequence, PROFILE, 25)),
                         [("intro", 50, 0, 0), ("cue_1", 30, 0, 0), ("blank", 3, 0, 0),
                          ("cue_2", 75, 0, 8), ("blank", 28, 0, 0), ("cue_3", 19, 0, 0),
                          ("cue_4", 75, 0, 8), ("blank", 28, 0, 0), ("cue_5", 75, 8, 0),
                          ("outro", 250, 0, 0)])

    def test_default_effect_is_slightly_slower_without_touching_dense_edges(self):
        from song_style import load_style
        p = load_style()["caption_fades"]
        seq = [("cue_26", 95), ("blank", 371), ("cue_27", 51), ("cue_28", 63)]
        self.assertEqual(list(plan_edges(seq, p, 25)),
                         [("cue_26", 95, 0, 10), ("blank", 371, 0, 0),
                          ("cue_27", 51, 8, 0), ("cue_28", 63, 0, 0)])

    def test_dense_block_stays_full_contrast(self):
        seq = [("blank", 4), ("cue_1", 52), ("cue_2", 30), ("blank", 6)]
        self.assertEqual(render_edges(Path("does-not-exist"), seq, PROFILE, 25), seq)

    def test_fades_are_eased_inside_cue_without_moving_frames(self):
        seq = [("blank", 36), ("cue_1", 49), ("blank", 30)]
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            for name, value in (("blank", 0), ("cue_1", 255)):
                Image.new("RGB", (4,4), (value,)*3).save(work / (name+".png"))
            out = render_edges(work, seq, PROFILE, 25)
            self.assertEqual(sum(f for _,f in out), 115)
            self.assertEqual(out[0], ("blank", 36))
            brightness = []
            for name, count in out:
                with Image.open(work / (name+".png")) as im:
                    brightness.extend([im.getpixel((0,0))[0]]*count)
            self.assertTrue(all(b == 0 for b in brightness[:36]+brightness[85:]))
            self.assertTrue(any(0 < b < 255 for b in brightness[36:44]))
            self.assertTrue(all(b == 255 for b in brightness[44:77]))
            self.assertTrue(any(0 < b < 255 for b in brightness[77:85]))

    def test_title_dissolve_is_before_first_cue_and_skips_tiny_intro(self):
        from caption_fades import intro_frames
        profile = PROFILE | {"intro_ms": 720}
        seq = [("intro", 60), ("cue_1", 60), ("cue_2", 31)]
        self.assertEqual(intro_frames(seq, profile, 25), 18)
        from song_style import load_style
        self.assertEqual(intro_frames([("intro", 120), ("cue_1", 60)],
                                      load_style()["caption_fades"], 25), 30)
        self.assertEqual(intro_frames([("intro", 5), ("cue_1", 60)], profile, 25), 0)
        self.assertEqual(intro_frames([("intro", 32), ("cue_1", 60)], profile, 25), 14)
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            for name, value in (("blank", 0), ("intro", 100), ("cue_1", 240), ("cue_2", 255)):
                Image.new("RGB", (4,4), (value,)*3).save(work / (name+".png"))
            out = render_edges(work, seq, profile, 25)
            self.assertEqual(sum(f for _,f in out), 151)
            self.assertEqual(out[0], ("intro", 42))
            self.assertEqual(out[18][0], "intro_dissolve_17")
            with Image.open(work / "intro_dissolve_17.png") as image:
                self.assertEqual(image.getpixel((0,0))[0], 0)
            self.assertEqual(out[19][0], "cue_1_fade_in_00")
            self.assertEqual(out[-1], ("cue_2", 31))
