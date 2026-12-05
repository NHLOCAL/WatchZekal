from pathlib import Path
import unittest

from PIL import Image, ImageDraw

from caption_typography import CaptionTypography, shared_caption


class SharedCaptionsTest(unittest.TestCase):
    def test_only_same_visible_single_line_merges(self):
        for left, right in (("זה אותו דבר", "זה  אותו דבר"), ("װאָס", "וואָס")):
            self.assertTrue(shared_caption(left, right))
        for left, right in (
            ("רחמינו", "רחמנו"), ("שלום?", "שלום!"),
            ("שָׁלוֹם", "שלום"), ("שלום\nוברכה", "שלום וברכה"), (" ", " "),
        ):
            self.assertFalse(shared_caption(left, right))

    def test_shared_center_and_unchanged_two_line_layout(self):
        assets = Path(__file__).resolve().parents[1] / "assets"
        ty = CaptionTypography(assets)
        im = Image.new("RGB", (1280,720))
        ty.draw_pair(ImageDraw.Draw(im), "זה אותו דבר", "זה אותו דבר")
        expected = Image.new("RGB", im.size)
        ty.draw(ImageDraw.Draw(expected), "זה אותו דבר", "hebrew", center_y=361)
        self.assertEqual(im.tobytes(), expected.tobytes())
        lo, hi = im.getbbox()[1::2]
        self.assertAlmostEqual((lo+hi)/2, 361, delta=3)
        pair = Image.new("RGB", im.size)
        ty.draw_pair(ImageDraw.Draw(pair), "דאָס", "זה")
        expected = Image.new("RGB", im.size)
        ty.draw(ImageDraw.Draw(expected), "דאָס", "source")
        ty.draw(ImageDraw.Draw(expected), "זה", "hebrew")
        self.assertEqual(pair.tobytes(), expected.tobytes())
