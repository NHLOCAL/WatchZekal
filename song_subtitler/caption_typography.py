"""Approved WatchZekal typography; check and render share the same RAQM geometry."""
from functools import lru_cache
from io import BytesIO
from pathlib import Path
import unicodedata

from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

from song_style import load_style

W, H = 1280, 720
MAX_WIDTH = load_style()["width"]
LIGATURES = str.maketrans({"װ": "וו", "ױ": "וי", "ײ": "יי"})


def normalize(text):
    return unicodedata.normalize("NFKC", text).translate(LIGATURES)


def shared_caption(source, hebrew):
    """Match only the same visible single line; never compare by similarity."""
    if len(source.splitlines()) != 1 or len(hebrew.splitlines()) != 1:
        return False
    return bool(source.strip()) and " ".join(normalize(source).split()) == " ".join(normalize(hebrew).split())


def direction(text):
    for char in text:
        bidi = unicodedata.bidirectional(char)
        if bidi in {"R", "AL"}:
            return "rtl"
        if bidi == "L":
            return "ltr"
    return "ltr"


def font_path(assets, name):
    roots = (
        Path(assets), Path(assets) / "fonts",
        Path("/usr/share/fonts/truetype/noto"), Path("/usr/share/fonts/google-noto"),
        Path("/usr/local/share/fonts"), Path.home() / ".local/share/fonts",
        Path("C:/Windows/Fonts"),
    )
    match = next((root / name for root in roots if (root / name).is_file()), None)
    if match is None:
        raise ValueError(f"Missing Noto font {name}; see song_subtitler/SONG_PIPELINE.md.")
    return match


@lru_cache(maxsize=12)
def matched_font(primary, latin, size):
    # Noto Hebrew's static distribution has Hebrew marks but no English punctuation
    # or digits. Merge compatible 1000-unit Noto faces only in memory so RAQM can
    # shape and reorder the entire mixed bidi line with no missing-glyph boxes.
    from fontTools.merge import Merger
    font = Merger().merge([str(primary), str(latin)])
    data = BytesIO()
    font.save(data)
    data.seek(0)
    return ImageFont.truetype(data, size, layout_engine=ImageFont.Layout.RAQM)


class CaptionTypography:
    def __init__(self, assets, theme="night", style=None):
        if not features.check_feature("raqm"):
            raise ValueError("Pillow with RAQM is required for mixed-direction WatchZekal captions.")
        self.style = load_style(style)
        self.max_width = self.style["width"]
        try:
            hebrew = font_path(assets, "NotoSansHebrew-Regular.ttf")
            regular = font_path(assets, "NotoSans-Regular.ttf")
            hebrew_bold = font_path(assets, "NotoSansHebrew-Bold.ttf")
            bold = font_path(assets, "NotoSans-Bold.ttf")
            self.fonts = {
                "source": matched_font(hebrew, regular, self.style["source"]["size"]),
                "hebrew": matched_font(hebrew_bold, bold, self.style["hebrew"]["size"]),
            }
        except ImportError as err:
            raise ValueError("fonttools is required for WatchZekal's bilingual Noto captions.") from err
        self.scratch = ImageDraw.Draw(Image.new("RGB", (1, 1)))

    def layout(self, text, role):
        original_lines = text.splitlines()
        if len(original_lines) != 1 or not original_lines[0].strip():
            raise ValueError(f"Approved {role} captions require exactly one non-empty line.")
        value = normalize(text.strip())
        bidi = "rtl" if role == "hebrew" else direction(value)
        font = self.fonts[role]
        bbox = self.scratch.textbbox((0, 0), value, font=font, direction=bidi)
        return value, bidi, font, bbox

    def measure(self, text, role):
        _, _, _, (x0, _, x1, _) = self.layout(text, role)
        return x1 - x0

    def draw(self, drawer, text, role, *, center_y=None):
        value, bidi, font, (x0, y0, x1, y1) = self.layout(text, role)
        width = x1 - x0
        if width > self.max_width:
            raise ValueError(f"{role} caption is {width}px wide; maximum {self.max_width}px: {text!r}")
        x = (W - width) / 2 - x0
        center_y = self.style[role]["center_y"] if center_y is None else center_y
        y = center_y - (y1 - y0) / 2 - y0
        drawer.text((x, y), value, font=font, direction=bidi, fill=self.style[role]["color"])


    def draw_pair(self, drawer, source, hebrew):
        if shared_caption(source, hebrew):
            center = (self.style["source"]["center_y"] + self.style["hebrew"]["center_y"]) / 2
            self.draw(drawer, hebrew, "hebrew", center_y=center)
        else:
            self.draw(drawer, source, "source")
            self.draw(drawer, hebrew, "hebrew")


class CaptionBackdrop:
    """Prepare the expensive, art-dependent filters once; mask them to actual ink."""

    def __init__(self, image, style=None):
        panel = self.panel = load_style(style)["panel"]
        self.original = image.convert("RGB")
        self.envelope = tuple(panel[name] for name in ("left", "top", "right", "bottom"))
        self.bounds = {}
        softened = self.original.filter(ImageFilter.GaussianBlur(radius=panel["blur_radius"]))
        strength = min(0.66, panel["tint_opacity"] * 1.4)
        tinted = Image.blend(softened, Image.new("RGB", image.size, panel["tint"]), strength)
        # Follow broad highlights, not ink edges. Preserve detail in already dark art.
        luminance = self.original.convert("L").filter(ImageFilter.GaussianBlur(radius=17))
        detail = luminance.point(lambda v: round(255 * (0.28 + 0.72 * min(1, max(0, (v - 44) / 60)))))
        self.soft = Image.composite(tinted, self.original, detail)

    def background(self, ink_bounds):
        """Return a shared RGB plate. None means clean art, e.g. for an instrumental."""
        if ink_bounds is None:
            return self.original
        x0, y0, x1, y1 = ink_bounds
        left, top, right, bottom = self.envelope
        feather = self.panel["edge_feather"]
        pad_x, pad_y = max(24, round(1.25 * feather)), max(16, round(feather))
        box = (max(left, x0-pad_x), max(top, y0-pad_y),
               min(right, x1+pad_x), min(bottom, y1+pad_y))
        if box[2] <= box[0] or box[3] <= box[1]:
            return self.original
        mask = Image.new("L", self.original.size)
        ImageDraw.Draw(mask).rounded_rectangle(box, radius=self.panel["corner_radius"], fill=255)
        spatial = mask.filter(ImageFilter.GaussianBlur(radius=feather))
        return Image.composite(self.soft, self.original, spatial)

    def save_cue(self, work, key, ink):
        bounds = self.bounds[key] = ink.getchannel("A").getbbox()
        frame = self.background(bounds).copy()
        if bounds:
            crop = ink.crop(bounds)
            crop.save(work / f"{key}_ink.png", compress_level=1)
            frame.paste(crop, bounds, crop)
        frame.save(work / f"{key}.png", compress_level=1)


def apply_caption_blur(image, style=None, *, ink_bounds=None):
    """Preview a single caption or the full configured envelope."""
    backdrop = CaptionBackdrop(image, style)
    return backdrop.background(ink_bounds or backdrop.envelope)
