import unittest

from PIL import Image, ImageChops

from opener_title import compose, validate_lines


class OpenerTitleTest(unittest.TestCase):
    def test_title_and_artist_share_the_center_without_touching_brand(self):
        canvas = Image.new("RGB", (1280,720), "#FBE8BF")
        ready = compose(canvas, ["Cry No", "More"], "יעקב שוואקי",
                        {"opener":{"center_x":918, "top_y":210, "title_width_px":480,"ink":"#571D21"}})
        difference = ImageChops.difference(ready, canvas)
        self.assertIsNotNone(difference.crop((800, 100, 1200, 170)).getbbox())
        left, top, right, bottom = difference.crop((0, 200, 1280, 640)).getbbox()
        self.assertLessEqual(abs((left+right)/2-918),4)
        self.assertGreaterEqual(top,10)
        self.assertGreater(bottom, 170)

    def test_reject_ambiguous_line_breaks(self):
        for bad in ([], ["two\nlines"], [""], "not an array"):
            with self.assertRaises(ValueError):
                validate_lines(bad, "Artist")
