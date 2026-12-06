import json
from array import array
from io import BytesIO
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image, ImageChops, ImageDraw, ImageStat

from caption_typography import CaptionTypography
from produce_song import check, commands, manifest, DEFAULT_SPONSOR_HTML
from sponsor import cache_key, find_chromium, sponsor_video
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
            self.assertEqual(style["sponsor"]["seconds"], 20)
        for override in ({"source":{"typo":1}}, {"width":1201}, {"panel":{"left":1279}},
                         {"source":{"center_y":400}}, {"panel":{"blur_radius":float("nan")}}):
            with self.subTest(override=override), self.assertRaises(ValueError):
                load_style(override)

    def test_mixed_script_fonts_and_nominal_positions(self):
        typography = CaptionTypography(DEFAULT_SPONSOR_HTML.parent.parent)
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

    def test_plan_uses_html_or_explicit_clip_without_generation(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)
            manifest_path = path / "song.json"
            data = dict(title="Synthetic", artist="Example", audio="audio.wav",
                        source="source.srt", hebrew="hebrew.srt", video="out.mp4")
            manifest_path.write_text(json.dumps(data), encoding="utf-8")
            self.assertIn("--outro-html", commands(manifest(manifest_path), object())[1])
            data["outro_video"] = "previous.mp4"
            manifest_path.write_text(json.dumps(data), encoding="utf-8")
            cmd = commands(manifest(manifest_path), object())[1]
            self.assertIn("--outro-video", cmd)
            self.assertNotIn("--outro-html", cmd)
            self.assertNotEqual(cache_key(10), cache_key(11))

    @unittest.skipUnless(all(shutil.which(s) for s in ("ffmpeg","ffprobe","node")), "requires FFmpeg and Node")
    def test_offline_render_of_real_style_and_exact_sponsor_cut(self):
        try:
            find_chromium()
        except ValueError as err:
            self.skipTest(str(err))
        with TemporaryDirectory() as temp, patch.dict("os.environ", {"WATCHZEKAL_CACHE_DIR": temp}):
            path = Path(temp)
            source = "1\n00:00:01,000 --> 00:00:03,000\nA quiet evening\n\n2\n00:00:03,200 --> 00:00:05,000\nמיט אַ גוטן וואָרט?\n"
            target = "1\n00:00:01,000 --> 00:00:03,000\nערב שקט\n\n2\n00:00:03,200 --> 00:00:05,000\nעם מילה טובה!\n"
            (path/"source.srt").write_text(source, encoding="utf-8")
            (path/"hebrew.srt").write_text(target, encoding="utf-8")
            Image.new("RGB",(1280,720),"#483257").save(path/"intro.png")
            Image.new("RGB",(1280,720),"#252631").save(path/"caption.png")
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","sine=frequency=250:d=7",
                            str(path/"audio.wav")], check=True)
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=650:d=6",
                            str(path / "sponsor.wav")], check=True)
            data = dict(title="Synthetic", artist="Example", audio="audio.wav",
                        source="source.srt", hebrew="hebrew.srt", intro_image="intro.png",
                        caption_image="caption.png", caption_blur=True, video="done.mp4",
                        outro_audio="sponsor.wav",
                        style={"panel":{"tint_opacity":0.41}})
            (path/"song.json").write_text(json.dumps(data),encoding="utf-8")
            config = manifest(path/"song.json")
            self.assertFalse(check(config)["needs_layout_edit"])
            _, render = commands(config, object())
            self.assertIn("--outro-html",render)
            self.assertTrue(config["outro_html"])
            clip = sponsor_video(20)
            before = clip.stat().st_mtime_ns
            result = subprocess.run(render, check=True, capture_output=True, text=True)
            self.assertNotIn("Rendering 20s sponsor", result.stderr)
            self.assertEqual(sponsor_video(20), clip)
            self.assertEqual(clip.stat().st_mtime_ns, before)

            def sponsor_frame(second):
                png = subprocess.check_output(["ffmpeg","-v","error","-ss",second,
                    "-i",str(clip),"-frames:v","1","-c:v","png","-f","image2pipe","-"])
                return Image.open(BytesIO(png)).convert("RGB")
            first, later = sponsor_frame("0.00"), sponsor_frame("4.00")
            delta = ImageChops.difference(first,later)
            text_noise = max(ImageStat.Stat(delta.crop((140,100,1140,465))).mean)
            wave_motion = max(ImageStat.Stat(delta.crop((0,470,1280,720))).mean)
            self.assertLess(text_noise, 0.6)
            self.assertGreater(wave_motion, 0.7)
            probe = subprocess.check_output(["ffprobe","-v","error","-show_entries",
                "stream=codec_type,width,height,avg_frame_rate,nb_frames,duration", "-of","json",
                str(path/"done.mp4")],text=True)
            video, audio = json.loads(probe)["streams"]
            self.assertEqual((video["width"], video["height"], video["avg_frame_rate"],
                              video["nb_frames"], video["duration"]),
                              (1280, 720, "25/1", "838", "33.520000"))
            self.assertEqual((audio["codec_type"], audio["duration"]), ("audio", "33.520000"))
            # Five seconds of opener pad, the seven-second song, then the 1.52-second hold.
            def peak(second):
                pcm = subprocess.check_output(["ffmpeg", "-v", "error", "-ss", second, "-i", str(path / "done.mp4"),
                                               "-t", "0.25", "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"])
                return max(abs(value) for value in array("h", pcm))
            self.assertLess(peak("4.00"), 4)
            self.assertGreater(peak("5.50"), 2500)
            self.assertLess(peak("12.50"), 4)
            self.assertGreater(peak("14.50"), 600)
            self.assertLess(peak("19.00"), 4)
            def corner_at(second):
                return subprocess.check_output(["ffmpeg","-v","error","-ss",second,
                    "-i",str(path/"done.mp4"),"-frames:v","1","-vf","crop=2:2:0:0",
                    "-f","rawvideo","-pix_fmt","rgb24","-"])[0]
            self.assertLess(corner_at("13.48"), 80)
            self.assertGreater(corner_at("15.00"), 150)


if __name__ == "__main__":
    unittest.main()
