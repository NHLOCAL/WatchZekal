#!/usr/bin/env python3
"""Read one local song manifest; plan, translate, check or render without hidden steps."""

import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import unicodedata

HERE = Path(__file__).resolve().parent
REQUIRED = {"title", "artist", "audio", "source", "hebrew", "video"}
PATHS = {"audio", "source", "hebrew", "video", "intro_image", "outro_image", "caption_image", "title_font", "assets", "context"}
CHOICES = {
    "theme": {"classic", "halo", "folio", "paper", "night"},
    "accent": {"teal", "amber", "violet", "blue", "rose", "olive"},
    "motif": {"none", "horizon", "rings", "ridge"},
}
DEFAULTS = {"theme": "paper", "accent": "amber", "motif": "none", "intro_baked": True}
MODEL = "gemini-4-argon"
DEFAULT_OUTRO = HERE.parent / "assets" / "brand" / "alefbot-end-credit.png"

def manifest(path):
    def no_duplicates(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"Duplicate manifest field: {key}")
            obj[key] = value
        return obj
    raw = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=no_duplicates)
    if not isinstance(raw, dict):
        raise ValueError("Manifest must be a JSON object")
    allowed = REQUIRED | PATHS | CHOICES.keys() | {"intro_baked", "outro_seconds"}
    missing, extra = REQUIRED - raw.keys(), raw.keys() - allowed
    if missing or extra:
        raise ValueError(f"Missing fields: {sorted(missing)}; unsupported fields: {sorted(extra)}")
    for key in raw:
        if key == "intro_baked":
            if not isinstance(raw[key], bool):
                raise ValueError("intro_baked must be true or false")
        elif key == "outro_seconds":
            seconds = raw[key]
            if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not 1 <= seconds <= 30 or not math.isfinite(seconds):
                raise ValueError("outro_seconds must be a number between 1 and 30")
        elif not isinstance(raw[key], str) or not raw[key].strip() or "\x00" in raw[key]:
            raise ValueError(f"{key} must be a non-empty string")
        elif key in CHOICES and raw[key] not in CHOICES[key]:
            raise ValueError(f"Unsupported {key}: {raw[key]}")
    if "intro_baked" in raw and not raw.get("intro_image"):
        raise ValueError("intro_baked requires intro_image")
    data = DEFAULTS | raw
    for key in PATHS & data.keys():
        data[key] = (path.absolute().parent / data[key]).resolve()
    if not data.get("outro_image") and DEFAULT_OUTRO.is_file():
        data["outro_image"] = DEFAULT_OUTRO
    if "outro_seconds" in raw and not data.get("outro_image"):
        raise ValueError("outro_seconds requires outro_image or the packaged end card")
    if len({data[key] for key in ("audio", "source", "hebrew", "video")}) != 4:
        raise ValueError("Audio, source, Hebrew and video paths must be distinct")
    return data

def check(data):
    from PIL import Image, ImageDraw, ImageFont
    from render_watch import W, WIDTH, ASSETS, SOURCE, TARGET, YIDDISH_LIGATURES, direction, read_srt
    src = read_srt(data["source"])
    he = read_srt(data["hebrew"])
    if [(c.num, c.start, c.end) for c in src] != [(c.num, c.start, c.end) for c in he]:
        raise ValueError("Source and Hebrew must have exactly the same ordered cue IDs and times")
    use = [SOURCE, TARGET] if data["theme"] == "classic" else [("Assistant-Bold.ttf", 62, 0), ("Assistant-Regular.ttf", 60, 0)]
    styles = [(s.font, s.size, s.stroke) if hasattr(s, "font") else s for s in use]
    assets = data.get("assets", ASSETS)
    def load(name, px):
        nested = assets / "fonts" / name
        return ImageFont.truetype(str(nested if nested.is_file() else assets / name), px, layout_engine=ImageFont.Layout.RAQM)
    faces = [load(s[0], s[1]) for s in styles]
    dr = ImageDraw.Draw(Image.new("RGB", (W, 16)))
    width_flags = []
    rate_flags = []
    for left, right in zip(src, he):
        for lang, cue, face, style in zip(("source", "hebrew"), (left, right), faces, styles):
            value = " ".join(unicodedata.normalize("NFKC", cue.text).translate(YIDDISH_LIGATURES).split())
            box = dr.textbbox((0, 0), value, font=face, direction=direction(value, "rtl"), stroke_width=style[2])
            measured = box[2] - box[0]
            if measured > WIDTH or len(cue.text.splitlines()) != 1:
                width_flags.append({"cue": cue.num, "track": lang, "width_px": measured,
                                    "explicit_rows": len(cue.text.splitlines())})
        duration = (left.end-left.start)/1000
        cps = len(" ".join(right.text.split()))/duration
        if not 1.2 <= duration <= 7 or cps > 17:
            rate_flags.append({"cue": left.num, "seconds": round(duration,3), "hebrew_cps": round(cps,1)})
    return {"cues": len(src), "limit_rows_total": 2, "width_px": WIDTH,
            "needs_layout_edit": width_flags, "advisory_pacing": rate_flags}

def commands(data, args):
    translate = [sys.executable, str(HERE / "rhyme_text.py"), "--source", str(data["source"]),
                 "--output", str(data["hebrew"]), "--model", MODEL]
    if data.get("context"):
        translate += ["--context", str(data["context"])]
    if getattr(args, "live", False):
        translate += ["--run"]
    elif getattr(args, "response_file", None):
        translate += ["--response-file", str(args.response_file.resolve())]
    else:
        translate += ["--dry-run"]
    render = [sys.executable, str(HERE / "render_watch.py"), "--audio", str(data["audio"]),
              "--source", str(data["source"]), "--target", str(data["hebrew"]), "--output",
              str(data["video"]), "--title", data["title"], "--artist", data["artist"],
              "--theme", data["theme"], "--accent", data["accent"], "--motif", data["motif"],
              "--strict-two-lines"]
    for field in ("assets", "intro_image", "title_font", "outro_image", "caption_image"):
        if data.get(field):
            render.extend(["--" + field.replace("_", "-"), str(data[field])])
    if data.get("intro_image") and data["intro_baked"]:
        render += ["--intro-baked"]
    if "outro_seconds" in data:
        render += ["--outro-seconds", str(data["outro_seconds"])]
    return translate, render

def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("manifest", type=Path)
    sub = cli.add_subparsers(dest="step", required=True)
    for name in ("plan", "check", "render"):
        sub.add_parser(name)
    t = sub.add_parser("translate")
    m = t.add_mutually_exclusive_group()
    m.add_argument("--live", action="store_true", help="Explicitly allow one text-only Argon request")
    m.add_argument("--response-file", type=Path, help="Reuse a private existing Argon JSON response offline")
    args = cli.parse_args(argv)
    try:
        data = manifest(args.manifest)
        translate, render = commands(data, args)
        if args.step == "plan":
            print(json.dumps({"translation_preview": translate, "render": render,
                              "limits": {"rows_total": 2, "live_requires": "translate --live",
                                         "external_audio": False}}, ensure_ascii=False, indent=2))
            return 0
        if args.step == "translate":
            return subprocess.run(translate, check=False).returncode
        result = check(data)
        print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
        if result["needs_layout_edit"]:
            print("Shorten the translation or split both cues at a reviewed timing; no video was rendered.", file=sys.stderr)
            return 2
        if args.step == "check":
            return 0
        return subprocess.run(render, check=False).returncode
    except (OSError, ValueError, subprocess.SubprocessError) as err:
        print(f"produce_song: {err}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    sys.exit(main())
