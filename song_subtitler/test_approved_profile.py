import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from PIL import Image, ImageDraw

from caption_typography import CaptionTypography
from produce_song import check, commands, manifest, DEFAULT_OUTRO
from song_style import load_style


class ApprovedProfileTests(unittest.TestCase):
    def test_partial_overrides_use_one_approved_profile(self):
        with TemporaryDirectory() as temp:
            override = Path(temp) / "style.json"
            override.write_text('{"source":{"size":76},"panel":{"tint_opacity":0.45}}')
            style = load_style(override)
            self.assertEqual(style["source"]["size"], 76)
            self.assertEqual(style["hebrew"]["size"], 82)
            self.assertEqual(style["width"], 1088)
            self.assertEqual(style["panel"]["tint_opacity"], 0.45)
            self.assertEqual(style["sponsor"]["seconds"], 10)
        for override in ({"source":{"typo":1}}, {"width":1201}, {"panel":{"left":1279}},
                         {"source":{"center_y":400}}, {"panel":{"blur_radius":float("nan")}}):
            with self.subTest(override=override), self.assertRaises(ValueError):
                load_style(override)

    def test_mixed_script_fonts_and_nominal_positions(self):
        typography = CaptionTypography(DEFAULT_OUTRO.parent.parent)
        # Identical fonts and positions are used to measure and draw, including punctuation.
        for text, role, ymin, ymax in (("װוּ בינסטו, 12?", "source", 268, 357),
                                       ("עברית ו-English, 12!", "hebrew", 363, 457)):
            width = typography.measure(text, role)
            image = Image.new("L", (1280,720))
            # draw with the production colors on RGB and then measure non-black pixels.
            image = image.convert("RGB")
            typography.draw(ImageDraw.Draw(image), text, role)
            left, top, right, bottom = image.getbbox()
            self.assertLessEqual(right-left, width+1)
            self.assertGreaterEqual(top, ymin)
            self.assertLessEqual(bottom, ymax)
            self.assertLessEqual(abs(round((left+right)/2)-640), 4)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
    def test_offline_render_of_real_style_and_exact_sponsor_cut(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)
            source = "1\n00:00:01,000 --> 00:00:03,000\nA quiet evening\n\n2\n00:00:03,200 --> 00:00:05,000\nמיט אַ גוטן וואָרט?\n"
            target = "1\n00:00:01,000 --> 00:00:03,000\nערב שקט\n\n2\n00:00:03,200 --> 00:00:05,000\nעם מילה טובה!\n"
            (path/"source.srt").write_text(source, encoding="utf-8")
            (path/"hebrew.srt").write_text(target, encoding="utf-8")
            Image.new("RGB",(1280,720),"#483257").save(path/"intro.png")
            Image.new("RGB",(1280,720),"#252631").save(path/"caption.png")
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","sine=frequency=250:d=7",
                            str(path/"audio.wav")], check=True)
            data = dict(title="Synthetic", artist="Example", audio="audio.wav",
                        source="source.srt", hebrew="hebrew.srt", intro_image="intro.png",
                        caption_image="caption.png", caption_blur=True, video="done.mp4",
                        style={"panel":{"tint_opacity":0.41}})
            (path/"song.json").write_text(json.dumps(data),encoding="utf-8")
            config = manifest(path/"song.json")
            self.assertFalse(check(config)["needs_layout_edit"])
            _, render = commands(config, object())
            self.assertIn("--outro-video",render)
            self.assertEqual(config["outro_video"], DEFAULT_OUTRO)
            subprocess.run(render, check=True, capture_output=True)
            probe = subprocess.check_output(["ffprobe","-v","error","-show_entries",
                "stream=codec_type,width,height,avg_frame_rate,nb_frames,duration", "-of","json",
                str(path/"done.mp4")],text=True)
            video, audio = json.loads(probe)["streams"]
            self.assertEqual((video["width"], video["height"], video["avg_frame_rate"],
                              video["nb_frames"], video["duration"]),
                             (1280, 720, "25/1", "375", "15.000000"))
            self.assertEqual((audio["codec_type"],audio["duration"]),("audio","15.000000"))
            def corner_at(second):
                return subprocess.check_output(["ffmpeg","-v","error","-ss",second,
                    "-i",str(path/"done.mp4"),"-frames:v","1","-vf","crop=2:2:0:0",
                    "-f","rawvideo","-pix_fmt","rgb24","-"])[0]
            self.assertLess(corner_at("4.96"), 80)
            self.assertGreater(corner_at("5.00"), 200)


if __name__ == "__main__":
    unittest.main()
