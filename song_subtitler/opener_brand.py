"""Draw the same Ze Kal credit on every 1280×720 opener before baking it."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ASSETS = Path(__file__).resolve().parents[1] / "assets"
# Thin spaces keep the slash compact without touching either word.
LABEL = "זה קל\u2009/\u2009מילים ותרגום"
INK = "#1C3534"  # Dark green from the official mark, not the song palette.


def draw_opener_brand(canvas, right=1192, top=109):
    """Composite the official mark at right and a single baseline of RTL type."""
    with Image.open(ASSETS / "brand" / "ze-kal-site-icon.png") as original:
        mark = original.convert("RGBA")
    mark = mark.crop(mark.getchannel("A").getbbox())
    mark.thumbnail((58, 58), Image.Resampling.LANCZOS)
    canvas.paste(mark, (right - mark.width, top), mark)
    face = ImageFont.truetype(
        str(ASSETS / "fonts" / "Assistant-Bold.ttf"), 32, layout_engine=ImageFont.Layout.RAQM
    )
    draw = ImageDraw.Draw(canvas)
    # Center the actual ink height next to the mark (including the slash).
    _, ink_top, _, ink_bottom = draw.textbbox(
        (0, 0), LABEL, font=face, direction="rtl", anchor="rs"
    )
    baseline = top + (mark.height - ink_top - ink_bottom) // 2
    draw.text(
        (right - mark.width - 12, baseline), LABEL,
        font=face, fill=INK, direction="rtl", anchor="rs",
    )


def main():
    from argparse import ArgumentParser

    parser = ArgumentParser(description=__doc__)
    parser.add_argument("artwork", type=Path, help="1280×720 opener with title and artist but no brand line")
    parser.add_argument("output", type=Path, help="New JPG or PNG for the manifest's intro_image")
    args = parser.parse_args()
    formats = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG"}
    format_name = formats.get(args.output.suffix.lower())
    if format_name is None:
        parser.error("output must use a PNG or JPEG extension")
    with Image.open(args.artwork) as source:
        if source.size != (1280, 720):
            parser.error("artwork must already be 1280×720")
        canvas = source.convert("RGB")
    draw_opener_brand(canvas)
    with args.output.open("xb") as target:
        canvas.save(target, format=format_name, quality=96, optimize=True)


if __name__ == "__main__":
    main()
