#!/usr/bin/env python3
"""Read one local song manifest; plan, translate, check or render without hidden steps."""

import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import unicodedata

from gemini_song import DEFAULT_MODEL, THINKING_LEVELS
from song_style import load_style
from sponsor import HTML as DEFAULT_SPONSOR_HTML, MUSIC as DEFAULT_SPONSOR_MUSIC

HERE = Path(__file__).resolve().parent
REQUIRED = {"title", "artist", "audio", "source", "hebrew", "video"}
PATHS = {"audio", "source", "hebrew", "video", "intro_image", "outro_image", "outro_video", "outro_audio", "caption_image", "title_font", "assets", "context"}
CHOICES = {
    "theme": {"classic", "halo", "folio", "paper", "night"},
    "accent": {"teal", "amber", "violet", "blue", "rose", "olive"},
    "motif": {"none", "horizon", "rings", "ridge"},
}
DEFAULTS = {"theme": "night", "accent": "amber", "motif": "none", "intro_baked": True}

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
    allowed = REQUIRED | PATHS | CHOICES.keys() | {"intro_baked", "outro_seconds", "caption_blur", "style", "instrumental_motion"}
    missing, extra = REQUIRED - raw.keys(), raw.keys() - allowed
    if missing or extra:
        raise ValueError(f"Missing fields: {sorted(missing)}; unsupported fields: {sorted(extra)}")
    for key in raw:
        if key in {"intro_baked", "caption_blur"}:
            if not isinstance(raw[key], bool):
                raise ValueError(f"{key} must be true or false")
        elif key == "instrumental_motion":
            from instrumental_motion import parse_motion
            raw[key] = parse_motion(raw[key])
        elif key == "style":
            if not isinstance(raw[key], (str, dict)) or raw[key] == "":
                raise ValueError("style must be a relative JSON path or an inline object")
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
    style_input = data.get("style")
    if isinstance(style_input, str):
        style_input = (path.absolute().parent / style_input).resolve()
    data["style"] = load_style(style_input)
    motion_seconds = data["style"]["sponsor"]["seconds"]
    for key in PATHS & data.keys():
        data[key] = (path.absolute().parent / data[key]).resolve()
    if data.get("caption_blur") and not data.get("caption_image"):
        raise ValueError("caption_blur requires caption_image")
    if data.get("outro_image") and data.get("outro_video"):
        raise ValueError("Choose only one outro asset")
    if not data.get("outro_image") and not data.get("outro_video") and DEFAULT_SPONSOR_HTML.is_file():
        data["outro_html"] = True
    motion = data.get("outro_video") or data.get("outro_html")
    if data.get("outro_audio") and not motion:
        raise ValueError("outro_audio requires a motion sponsor")
    if motion and data.get("outro_seconds") not in (None, motion_seconds):
        raise ValueError("outro_seconds conflicts with the motion sponsor duration in style")
    if "outro_seconds" in raw and not (motion or data.get("outro_image")):
        raise ValueError("outro_seconds requires an outro asset")
    if len({data[key] for key in ("audio", "source", "hebrew", "video")}) != 4:
        raise ValueError("Audio, source, Hebrew and video paths must be distinct")
    return data

def caption_samples(sequence, widths, profile, fps):
    """Choose actual output frames from the renderer's timeline, including lead-in."""
    from caption_fades import plan_edges
    samples = {}
    offset = 0
    previous = None
    holds = []
    for key, count, up, down in plan_edges(sequence, profile, fps):
        if key.startswith("cue_"):
            num = int(key[4:])
            if num in widths:
                holds.append((widths[num], num, offset + count//2))
            if previous is not None:
                gap = offset - previous[1]
                if gap == 0:
                    samples.setdefault("direct_cut", dict(cue=num, frame=offset))
                elif gap * 1000 < profile["min_gap_ms"] * fps:
                    samples.setdefault("brief_gap", dict(cue=num, frame=previous[1], frames=gap))
                if previous[2] and up:
                    samples.setdefault("fade_pair", dict(cue=previous[0], frame=previous[1]-previous[2],
                                                         out_frames=previous[2], gap_frames=gap,
                                                         next_cue=num, in_frames=up))
            previous = num, offset+count, down
        offset += count
    if holds:
        for label, (width, num, frame) in (("narrowest", min(holds)), ("widest", max(holds))):
            samples[label] = dict(cue=num, width_px=width, frame=frame)
    for sample in samples.values():
        sample["seconds"] = sample["frame"] / fps
    return samples


def check(data):
    from PIL import Image, ImageDraw, ImageFont
    from render_watch import W, WIDTH, ASSETS, SOURCE, TARGET, YIDDISH_LIGATURES, direction, read_srt
    from lyric_punctuation import cue_tone
    from instrumental_motion import motion_spans
    from render_watch import FPS, FRAME_MS, audio_frames, configured_outro_timing, frame_at, intro_lead_in
    src = read_srt(data["source"], lyric_punctuation=True)
    he = read_srt(data["hebrew"], lyric_punctuation=True)
    if [(c.num, c.start, c.end) for c in src] != [(c.num, c.start, c.end) for c in he]:
        raise ValueError("Source and Hebrew must have exactly the same ordered cue IDs and times")
    audio_end = audio_frames(data["audio"])
    motion = data.get("outro_video") or data.get("outro_html")
    if motion:
        audio_frames(data.get("outro_audio", DEFAULT_SPONSOR_MUSIC))
    outro_start, _ = configured_outro_timing(src, audio_end, data["style"], motion,
                                              data.get("outro_image"), data.get("outro_seconds"))
    spans = motion_spans(data["audio"], data.get("instrumental_motion"), src, frame_at, FPS,
                         audio_end, outro_start, frame_at(data["style"]["caption_fades"]["intro_ms"]))
    from caption_typography import CaptionTypography, shared_caption
    assets = data.get("assets", ASSETS)
    approved = CaptionTypography(assets, style=data.get("style")) if data["theme"] == "night" else None
    use = [SOURCE, TARGET] if data["theme"] == "classic" else [("Assistant-Bold.ttf", 62, 0), ("Assistant-Regular.ttf", 60, 0)]
    styles = [(s.font, s.size, s.stroke) if hasattr(s, "font") else s for s in use]
    def load(name, px):
        nested = assets / "fonts" / name
        return ImageFont.truetype(str(nested if nested.is_file() else assets / name), px, layout_engine=ImageFont.Layout.RAQM)
    faces = [None, None] if approved else [load(s[0], s[1]) for s in styles]
    dr = ImageDraw.Draw(Image.new("RGB", (W, 16)))
    width = approved.max_width if approved else WIDTH
    width_flags = []
    widths = {}
    rate_flags = []
    tone_flags = []
    shared_cues = []
    for left, right in zip(src, he):
        same = shared_caption(left.text, right.text)
        if same:
            shared_cues.append(left.num)
        left_tone, right_tone = cue_tone(left.text), cue_tone(right.text)
        if left_tone != right_tone:
            tone_flags.append({"cue": left.num, "source": left_tone, "hebrew": right_tone})
        for lang, cue, face, style in zip(("source", "hebrew"), (left, right), faces, styles):
            if same and lang == "source":
                continue  # The single visible line uses the Hebrew track typography.
            rows = len(cue.text.splitlines())
            if rows != 1:
                measured = None
            elif approved:
                measured = approved.measure(cue.text, lang)
            else:
                value = " ".join(unicodedata.normalize("NFKC", cue.text).translate(YIDDISH_LIGATURES).split())
                box = dr.textbbox((0, 0), value, font=face, direction=direction(value, "rtl"), stroke_width=style[2])
                measured = box[2] - box[0]
            if measured is None or measured > width:
                width_flags.append({"cue": cue.num, "track": lang, "width_px": measured, "explicit_rows": rows})
            if measured is not None:
                widths[cue.num] = max(widths.get(cue.num, 0), measured)
        duration = (left.end-left.start)/1000
        cps = len(" ".join(right.text.split()))/duration
        if not 1.2 <= duration <= 7 or cps > 17:
            rate_flags.append({"cue": left.num, "seconds": round(duration,3), "hebrew_cps": round(cps,1)})
    from render_watch import timeline
    lead = intro_lead_in(src, data["style"]["short_intro"])
    seq = timeline(src, outro_start if outro_start is not None else audio_end)
    if lead:
        if seq and seq[0][0] == "intro":
            lead_count = seq.pop(0)[1]
        else:
            lead_count = 0
        seq.insert(0, ("intro", lead + lead_count))
    return {"cues": len(src), "limit_rows_total": 2, "width_px": width,
            "intro_lead_in_ms": lead * FRAME_MS,
            "caption_samples": caption_samples(seq, widths, data["style"]["caption_fades"], FPS),
            "instrumental_motion_seconds": [[round(start / FPS, 2), round(end / FPS, 2)] for start, end in spans],
            "needs_layout_edit": width_flags, "shared_caption_cues": shared_cues, "advisory_pacing": rate_flags,
            "advisory_punctuation": tone_flags}

def commands(data, args):
    translate = [sys.executable, str(HERE / "rhyme_text.py"), "--source", str(data["source"]),
                 "--output", str(data["hebrew"]), "--model", getattr(args, "model", DEFAULT_MODEL)]
    if getattr(args, "thinking_level", None):
        translate += ["--thinking-level", args.thinking_level]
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
    for field in ("assets", "intro_image", "title_font", "outro_image", "outro_video", "outro_audio", "caption_image"):
        if data.get(field):
            render.extend(["--" + field.replace("_", "-"), str(data[field])])
    if data.get("intro_image") and data["intro_baked"]:
        render += ["--intro-baked"]
    if data.get("outro_html"):
        render += ["--outro-html"]
    if data.get("style") != load_style():
        render += ["--style-json", json.dumps(data["style"], sort_keys=True)]
    if data.get("caption_blur"):
        render += ["--caption-blur"]
    if "instrumental_motion" in data:
        render += ["--instrumental-motion", json.dumps(data["instrumental_motion"])]
    if "outro_seconds" in data:
        render += ["--outro-seconds", str(data["outro_seconds"])]
    return translate, render

def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("manifest", type=Path)
    sub = cli.add_subparsers(dest="step", required=True)
    for name in ("plan", "check", "render", "verify-audio"):
        sub.add_parser(name)
    t = sub.add_parser("translate")
    t.add_argument("--model", default=DEFAULT_MODEL, help=f"Gemini model ID (defaults to {DEFAULT_MODEL})")
    t.add_argument("--thinking-level", type=str.upper, choices=THINKING_LEVELS,
                   help="Use HIGH for difficult translation (default MEDIUM)")
    m = t.add_mutually_exclusive_group()
    m.add_argument("--live", action="store_true", help="Explicitly allow one text-only Gemini request")
    m.add_argument("--response-file", type=Path, help="Reuse a private existing Gemini JSON response offline")
    args = cli.parse_args(argv)
    try:
        data = manifest(args.manifest)
        if args.step == "verify-audio":
            from render_watch import audio_frames, FPS
            from sponsor_fade import verify_sponsor_audio
            if not (data.get("outro_html") or data.get("outro_video")) or data.get("outro_audio"):
                raise ValueError("verify-audio expects the standard motion sponsor music")
            seconds = data["style"]["sponsor"]["seconds"]
            start = audio_frames(data["video"]) / FPS - seconds
            if start < 0:
                raise ValueError("Video is shorter than its sponsor")
            verify_sponsor_audio(data["video"], start, min(seconds, audio_frames(DEFAULT_SPONSOR_MUSIC) / FPS))
            print(f"Sponsor audio present at {start:.2f}s")
            return 0
        translate, render = commands(data, args)
        if args.step == "plan":
            print(json.dumps({"translation_preview": translate, "render": render,
                              "limits": {"rows_total": 2, "live_requires": "translate --live",
                                         "external_audio": False},
                              "sponsor_source": str(DEFAULT_SPONSOR_HTML) if data.get("outro_html") else None}, ensure_ascii=False, indent=2))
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
        if data["theme"] == "night" and not any(data.get(k) for k in ("outro_video", "outro_image", "outro_html")):
            raise ValueError("Approved sponsor source not found; restore the HTML or supply an explicit outro_video.")
        return subprocess.run(render, check=False).returncode
    except (OSError, ValueError, subprocess.SubprocessError) as err:
        print(f"produce_song: {err}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    sys.exit(main())
