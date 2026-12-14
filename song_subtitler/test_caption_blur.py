import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw

from caption_fades import render_edges
from caption_typography import CaptionBackdrop, apply_caption_blur
from song_style import load_style


class CaptionBlurTests(unittest.TestCase):
    def test_feather_and_brightness_responsiveness(self):
        image = Image.new("RGB", (1280, 720), "#363636")
        ImageDraw.Draw(image).rectangle((640, 0, 1279, 719), fill="#a0a0a0")
        softened = apply_caption_blur(image)
        loss = lambda x, y: image.getpixel((x, y))[0] - softened.getpixel((x, y))[0]
        self.assertGreater(loss(950, 360), 4 * loss(300, 360))
        self.assertEqual(loss(950, 0), 0)
        self.assertLess(loss(950, 175), loss(950, 222))
        self.assertLess(loss(950, 222), loss(950, 270))
        self.assertLess(loss(950, 270), loss(950, 360))

    def test_zero_effect_settings_leave_art_unchanged(self):
        image = Image.new("RGB", (1280, 720), "#7f7f7f")
        self.assertEqual(apply_caption_blur(image, {"panel": {"blur_radius": 0, "tint_opacity": 0}}).tobytes(),
                         image.tobytes())

    def test_backdrop_tracks_caption_width_and_shared_line_height(self):
        art = Image.new("RGB", (1280, 720), "white")
        backdrop = CaptionBackdrop(art)
        short = backdrop.background((520, 285, 760, 440))
        wide = backdrop.background((140, 285, 1140, 440))
        shared = backdrop.background((520, 330, 760, 390))
        self.assertEqual(backdrop.background(None).tobytes(), art.tobytes())
        self.assertEqual(short.getpixel((220, 360)), (255, 255, 255))
        self.assertLess(wide.getpixel((220, 360))[0], 220)
        self.assertLess(shared.getpixel((640, 360))[0], 220)
        self.assertLess(short.getpixel((640, 275))[0], shared.getpixel((640, 275))[0])

    def test_cuts_and_brief_pauses_ease_the_backdrop_without_blending_words(self):
        art = Image.new("RGB", (1280, 720), (200, 200, 200))
        backdrop = CaptionBackdrop(art)
        seq = [("cue_1", 30), ("cue_2", 30), ("blank", 7), ("cue_1", 30),
               ("blank", 100), ("cue_2", 30)]
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            art.save(work / "blank.png")
            for key, width, color in [("cue_1", 200, "red"), ("cue_2", 1000, "blue")]:
                ink = Image.new("RGBA", art.size)
                ImageDraw.Draw(ink).rectangle((640 - width // 2, 295, 640 + width // 2, 425),
                                             outline=color, width=8)
                backdrop.save_cue(work, key, ink)
            out = render_edges(work, seq, load_style()["caption_fades"], 25, backdrop=backdrop)
            frames = []
            for name, count in out:
                self.assertGreater(count, 0)
                with Image.open(work / (name + ".png")) as im:
                    # Measure the ink separately from the empty center and left margin.
                    frames.extend([(im.getpixel((640, 298)), im.getpixel((640, 360))[0],
                                    im.getpixel((260, 360))[0])] * count)
        self.assertEqual(len(frames), sum(n for _, n in seq))
        ink, center, margin = zip(*frames)
        self.assertEqual(ink[29], (255, 0, 0))
        self.assertEqual(ink[30], (0, 0, 255))
        self.assertTrue(all(max(rgb) <= 200 for rgb in ink[60:67]))
        self.assertLess(max(center[55:72]), 170)
        self.assertEqual(center[147], 200)
        self.assertEqual(margin[15], 200)
        self.assertLess(margin[45], 170)
        self.assertEqual(margin[82], 200)
        # A step at any cut would be as large as the entire contrast change.
        swing = margin[15] - margin[45]
        self.assertLess(max(abs(a - b) for a, b in zip(margin, margin[1:])), swing / 2)
