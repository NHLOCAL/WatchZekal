import unittest
from PIL import Image, ImageDraw

from caption_typography import apply_caption_blur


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
