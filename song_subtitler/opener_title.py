"""Bake the approved centered Suez One / David Libre opener onto clean artwork."""
import argparse
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from caption_typography import direction
from opener_brand import ASSETS, draw_opener_brand
from song_style import load_style, read_object

SIZE = (1280, 720)
TITLE = ASSETS / "fonts" / "SuezOne-Regular.ttf"
ARTIST = ASSETS / "fonts" / "DavidLibre-Regular.ttf"


@lru_cache(maxsize=32)
def face(path, size):
    return ImageFont.truetype(str(path), size, layout_engine=ImageFont.Layout.RAQM)


def validate_lines(items, artist):
    if (not isinstance(items, list) or not 1 <= len(items) <= 3 or
            any(not isinstance(s, str) or not s.strip() or len(s.splitlines()) != 1 for s in items)):
        raise ValueError("title_lines must contain one to three non-empty lines")
    if not isinstance(artist, str) or not artist.strip() or len(artist.splitlines()) != 1:
        raise ValueError("artist must be one non-empty line")


def line(draw, text, font, color, x, top):
    bidi = direction(text)
    l, y1, r, y2 = draw.textbbox((x, 0), text, font=font, direction=bidi, anchor="mt")
    bottom = top+y2-y1
    if l < 55 or r > SIZE[0]-55 or bottom > SIZE[1]-55:
        raise ValueError("title or artist leaves the safe canvas; adjust its width or line breaks")
    draw.text((x, top-y1), text, font=font, direction=bidi, anchor="mt", fill=color)
    return bottom


def compose(art, title_lines, artist, style=None):
    validate_lines(title_lines, artist)
    p = load_style(style)["opener"]
    canvas = ImageOps.fit(ImageOps.exif_transpose(art).convert("RGB"), SIZE, Image.Resampling.LANCZOS)
    draw_opener_brand(canvas)
    draw = ImageDraw.Draw(canvas)
    at_100 = face(TITLE, 100)
    width = max(draw.textlength(text, font=at_100, direction=direction(text)) for text in title_lines)
    size = min(p["title_px_limit"], round(100 * p["title_width_px"] / max(1, width)))
    if size < 48:
        raise ValueError("title too long; choose another line break instead of shrinking it")
    title = face(TITLE, size)
    size_gap = max(p["min_title_gap"], round(size*.18))
    y = p["top_y"]
    for text in title_lines:
        bottom = line(draw, text, title, p["ink"], p["center_x"], y)
        y = bottom+size_gap
    line(draw, artist, face(ARTIST, p["artist_size"]), p["ink"], p["center_x"], bottom+p["artist_gap"])
    return canvas


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artwork", type=Path)
    parser.add_argument("opener", type=Path, help='JSON with title_lines, artist, and optional style overrides')
    parser.add_argument("output", type=Path, help="New .jpg or .png for song.json intro_image")
    options = parser.parse_args()
    formats = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG"}
    if options.output.suffix.lower() not in formats:
        parser.error("output must use a PNG or JPEG extension")
    spec = read_object(options.opener)
    if not isinstance(spec, dict) or set(spec) - {"title_lines", "artist", "style"}:
        parser.error("expected a JSON object with title_lines, artist and optional style")
    with Image.open(options.artwork) as source:
        canvas = compose(source, spec.get("title_lines"), spec.get("artist"), spec.get("style"))
    with options.output.open("xb") as target:
        canvas.save(target, format=formats[options.output.suffix.lower()], quality=96, optimize=True)


if __name__ == "__main__":
    main()
