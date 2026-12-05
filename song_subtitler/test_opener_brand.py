import unittest

from PIL import Image, ImageChops

from opener_brand import INK, LABEL, draw_opener_brand


class OpenerBrandTest(unittest.TestCase):
    def test_credit_uses_fixed_ink_and_does_not_touch_the_song_title(self):
        for background in ("#FAE8C3", "#D7C6DA"):
            with self.subTest(background=background):
                clean = Image.new("RGB", (1280, 720), background)
                branded = clean.copy()
                draw_opener_brand(branded)
                bounds = ImageChops.difference(clean, branded).getbbox()
                self.assertIsNotNone(bounds)
                self.assertGreater(bounds[0], 780)
                self.assertGreaterEqual(bounds[1], 109)
                self.assertLessEqual(bounds[2], 1192)
                self.assertLessEqual(bounds[3], 167)
                credit = branded.crop((800, 109, 1122, 167))
                ink = tuple(bytes.fromhex(INK[1:]))
                self.assertIn(ink, {pixel for _, pixel in credit.getcolors(credit.width * credit.height)})
        self.assertEqual(LABEL.replace("\u2009", " "), "זה קל / מילים ותרגום")
