#!/usr/bin/env python3
"""Burn paired SRT cues into a private WatchZekal 720p MP4.

Requires Pillow with RAQM (HarfBuzz/FriBidi), ffmpeg, ffprobe and WatchZekal assets.
Rules: strictly paired cue IDs/times; latest start wins overlaps without flicker;
uncovered time after the intro uses the subtitle background.
"""
import argparse
import bisect
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps, features

from lyric_style import ACCENTS, MOTIFS, background as theme_background, safest_break, reading_flags

ASSETS = Path(__file__).resolve().parent.parent / "assets"
W, H, FPS = 1280, 720, 25
FRAME_MS = 1000 // FPS
WIDTH = W - 2*96
YIDDISH_LIGATURES = str.maketrans({"װ": "וו", "ױ": "וי", "ײ": "יי"})
TS = r"(\d{2,}:\d{2}:\d{2}[,.]\d{3})"


@dataclass(frozen=True)
class Cue:
    num: int
    start: int
    end: int
    text: str


@dataclass(frozen=True)
class Style:
    font: str
    size: int
    fill: str
    outline: str
    stroke: int


TITLE = Style("Alef-Bold.ttf", 120, "#440B7A", "white", 4)
ARTIST = Style("Alef-Bold.ttf", 85, "#024266", "white", 2)
SOURCE = Style("Assistant-Regular.ttf", 62, "black", "#9FF0F4", 2)
TARGET = Style("Assistant-Regular.ttf", 57, "black", "#FAFAFA", 1)


def ms(timestamp):
    h, m, s, sub = map(int, re.split("[:,.]", timestamp))
    if m > 59 or s > 59:
        raise ValueError(f"invalid SRT timestamp: {timestamp}")
    return ((h * 60 + m) * 60 + s) * 1000 + sub


def read_srt(path):
    raw = path.read_text(encoding="utf-8-sig").strip()
    if not raw:
        raise ValueError(f"{path.name}: empty SRT")
    cues = []
    ids = set()
    for i, block in enumerate(re.split(r"\n(?:[ \t]*\n)+", raw), 1):
        parts = block.split("\n", 2)
        if len(parts) != 3 or not re.fullmatch(r"[0-9]+", parts[0].strip()):
            raise ValueError(f"{path.name}: malformed cue {i}")
        timing = re.fullmatch(TS + r"\s*-->\s*" + TS + r"\s*", parts[1].strip())
        if not timing:
            raise ValueError(f"{path.name}: invalid timing in cue {i}")
        num = int(parts[0])
        start, end = map(ms, timing.groups())
        cue_text = parts[2].strip()
        if num in ids or end <= start or not cue_text:
            raise ValueError(f"{path.name}: duplicate ID, empty text or invalid range in cue {i}")
        if cues and start < cues[-1].start:
            raise ValueError(f"{path.name}: cue {i} out of time order")
        ids.add(num)
        cues.append(Cue(num, start, end, cue_text))
    return cues


def direction(value, default):
    for char in value:
        bidi = unicodedata.bidirectional(char)
        if bidi in {"AL", "R"}:
            return "rtl"
        if bidi == "L":
            return "ltr"
    return default


def graphemes(word):
    # Preserve combining points/marks when a single overlong token must wrap.
    clusters = []
    for c in word:
        if clusters and (unicodedata.category(c).startswith("M") or c == "\u200d" or clusters[-1].endswith("\u200d")):
            clusters[-1] += c
        else:
            clusters.append(c)
    return clusters


def wrap(text, font, draw, stroke, default):
    out = []
    # The supplied WatchZekal fonts lack U+05F0..U+05F2. Expand those
    # spelling ligatures in display text only, and preserve the original SRT.
    text = unicodedata.normalize("NFKC", text).translate(YIDDISH_LIGATURES)
    for paragraph in text.splitlines():
        # A soft-wrapped continuation retains the base direction of its logical paragraph.
        direct = direction(paragraph, default)

        def fits(s):
            a, _, b, _ = draw.textbbox((0, 0), s, font=font, direction=direct, stroke_width=stroke)
            return b-a <= WIDTH

        line = ""
        for word in paragraph.split():
            trial = f"{line} {word}" if line else word
            if fits(trial):
                line = trial
                continue
            if line:
                out.append((line, direct))
                line = ""
            if fits(word):
                line = word
                continue
            for cluster in graphemes(word):
                if line and not fits(line + cluster):
                    out.append((line, direct))
                    line = ""
                line += cluster
                if not fits(line):
                    raise ValueError("a subtitle grapheme exceeds safe width")
        if line:
            out.append((line, direct))
    return out


class Renderer:
    def __init__(self, assets, work, theme="classic", accent="teal", motif="none"):
        self.assets = assets
        self.work = work
        self.cache = {}
        self.theme, self.accent, self.motif = theme, accent, motif
        self.sub_bg = self.background("subtitle.jpg")
        self.intro_bg = self.background("intro.jpg")

    def asset(self, name, subdir):
        candidate = self.assets / subdir / name
        return candidate if candidate.is_file() else self.assets / name

    def background(self, name):
        if self.theme != "classic":
            return theme_background(self.theme, self.accent, (W,H), name=="intro.jpg", self.motif)
        with Image.open(self.asset(name, Path("backgrounds") / "songs")) as image:
            return ImageOps.fit(ImageOps.exif_transpose(image).convert("RGB"), (W, H), Image.Resampling.LANCZOS)

    def layout(self, draw, text, style, default, factor):
        size = round(style.size * factor)
        key = (style.font, size)
        if key not in self.cache:
            self.cache[key] = ImageFont.truetype(str(self.asset(style.font, "fonts")), size, layout_engine=ImageFont.Layout.RAQM)
        font = self.cache[key]
        rows = []
        wrapped=[]
        if self.theme!="classic":
            logical=unicodedata.normalize("NFC",text).translate(YIDDISH_LIGATURES)
            failed=False
            for para in logical.splitlines():
                direct=direction(para,default)
                def width_of(v):
                    bbox=draw.textbbox((0,0),v,font=font,direction=direct,stroke_width=style.stroke)
                    return bbox[2]-bbox[0]
                lines=safest_break(para,width_of,WIDTH)
                if lines is None:
                    failed=True
                    break
                wrapped.extend((line,direct) for line in lines)
            if failed:wrapped=[]
        if not wrapped:wrapped=wrap(text,font,draw,style.stroke,default)
        for line, direct in wrapped:
            box = draw.textbbox((0, 0), line, font=font, direction=direct, stroke_width=style.stroke)
            rows.append((line, direct, box))
        if not rows:
            raise ValueError("title, artist and all cue text must be nonempty")
        return (font, rows, style)

    @staticmethod
    def extent(block, gap):
        _, rows, _ = block
        return sum(b[3] - b[1] for _, _, b in rows) + gap * (len(rows)-1)

    @staticmethod
    def paint(draw, block, y, gap):
        font, rows, style = block
        for line, direct, (l, t, r, b) in rows:
            draw.text(((W-(r-l))/2-l, y-t), line, font=font, direction=direct,
                      fill=style.fill, stroke_width=style.stroke, stroke_fill=style.outline)
            y += b-t+gap

    def frame(self, name, upper=None, lower=None, intro=False, duration=None):
        frame = (self.intro_bg if intro else self.sub_bg).copy()
        if upper is not None:
            draw = ImageDraw.Draw(frame)
            styles = (TITLE, ARTIST) if intro else (SOURCE, TARGET)
            if self.theme!="classic":
                styles=(Style("Alef-Bold.ttf",88,"#F7F9F9","#090F19",0),
                        Style("Assistant-Regular.ttf",58,"#CFE2E5","#090F19",0)) if intro else (
                        Style("Assistant-Bold.ttf",62,"#F7F9F9","#090F19",0),
                        Style("Assistant-Regular.ttf",60,"#D8E9EB","#090F19",0))
            sy = 40
            gap = 15
            top, bottom = 50, H-60
            for scale in (1, .95, .90, .85, .80, .75, .70, .65):
                a = self.layout(draw, upper, styles[0], "rtl", scale)
                b = self.layout(draw, lower, styles[1], "rtl", scale)
                ah, bh = self.extent(a, gap), self.extent(b, gap)
                total = ah + sy + bh
                if total <= bottom-top and (self.theme=="classic" or max(len(a[1]),len(b[1]))<=2):
                    break
            else:
                raise ValueError(f"{name}: text too long for readable layout; split the paired cue")
            y = round((top+bottom-total)/2)
            if intro:
                # Match WatchZekal: title centered; artist follows, unless that would clip.
                y = max(top, min((H-ah)//2, bottom-total))
            if self.theme!="classic" and not intro:
                if ah>150 or bh>150: raise ValueError(f"{name}: subtitle blocks exceed the safe zone")
                self.paint(draw,a,round(250-ah/2),gap)
                self.paint(draw,b,round(464-bh/2),gap)
                if duration is not None:
                    flags=reading_flags(upper,lower,duration,len(a[1]),len(b[1]))
                    if flags: print(f"{name}: {','.join(flags)}",file=sys.stderr)
            else:
                self.paint(draw,a,y,gap)
                self.paint(draw,b,y+ah+sy,gap)
        frame.save(self.work / (name+".png"), compress_level=1)


def frame_at(time_ms):
    return (time_ms + FRAME_MS - 1) // FRAME_MS


def timeline(cues, frame_count):
    starts = [frame_at(c.start) for c in cues]
    ends = [frame_at(c.end) for c in cues]
    cuts = sorted({0, frame_count} | {t for t in starts+ends if 0 < t < frame_count})
    result = []
    for start, end in zip(cuts, cuts[1:]):
        if start < starts[0]:
            key = "intro"
        else:
            last = bisect.bisect_right(starts, start)
            key = next((f"cue_{cues[i].num}" for i in range(last-1, -1, -1) if start < ends[i]), "blank")
        if result and result[-1][0] == key:
            result[-1] = (key, result[-1][1]+end-start)
        else:
            result.append((key,end-start))
    return result


def audio_frames(path):
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                        "stream=duration:format=duration", "-of", "json", str(path.resolve())],
                       check=True, capture_output=True, text=True)
    data = json.loads(p.stdout)
    if not data.get("streams"):
        raise ValueError("audio file has no audio stream")
    duration = data["streams"][0].get("duration", data.get("format", {}).get("duration"))
    if duration is None or not math.isfinite(float(duration)) or float(duration) <= 0:
        raise ValueError("audio file has no valid duration")
    return math.ceil(float(duration) * FPS)


def run(args):
    if not features.check("raqm"):
        raise ValueError("Pillow must include RAQM for correct Hebrew/Yiddish shaping")
    inputs = [p.resolve() for p in (args.audio, args.source, args.target)]
    output = args.output.resolve()
    if output in inputs:
        raise ValueError("output must not overwrite an input")
    if output.exists():
        raise ValueError("output already exists")
    src, dst = read_srt(args.source), read_srt(args.target)
    if [(c.num, c.start, c.end) for c in src] != [(c.num, c.start, c.end) for c in dst]:
        raise ValueError("SRT cue IDs and start/end timestamps must match exactly")
    frames = audio_frames(args.audio)
    for cue in src:
        if frame_at(cue.start) >= min(frames, frame_at(cue.end)):
            raise ValueError(f"cue {cue.num} starts after the audio or is not visible at 25 fps")
        if cue.end > frames*FRAME_MS+250:
            raise ValueError(f"cue {cue.num} ends more than 250 ms beyond the audio")
    overlap_count = 0
    prev_end = 0
    for cue in src:
        overlap_count += cue.start < prev_end
        prev_end = max(prev_end, cue.end)
    if overlap_count:
        print(f"{overlap_count} overlapping cues; latest start wins, earlier cue resumes if still active.", file=sys.stderr)
    with tempfile.TemporaryDirectory(prefix=".watch-render-", dir=output.parent) as temp:
        work = Path(temp)
        r = Renderer(args.assets, work, args.theme, args.accent, args.motif)
        seq = timeline(src, frames)
        required = {key for key, _ in seq}
        if "intro" in required:
            r.frame("intro", args.title, args.artist, intro=True)
        if "blank" in required:
            r.frame("blank")
        for a,b in zip(src, dst):
            key = f"cue_{a.num}"
            if key in required:
                r.frame(key, a.text, b.text, duration=(a.end-a.start)/1000)
        # Sparse PNG timestamps: decoding cost is one image per cue rather than one per frame.
        lines = ["ffconcat version 1.0"]
        for key, count in seq:
            lines += [f"file {key}.png", f"duration {count/FPS:.2f}"]
        lines.append(f"file {seq[-1][0]}.png")
        stream = work/"timeline.ffconcat"
        stream.write_text("\n".join(lines)+"\n", encoding="ascii")
        sample = work/"render.mp4"
        command = ["ffmpeg", "-nostdin", "-v", "error", "-f", "concat", "-safe", "1",
                   "-i", str(stream), "-i", str(args.audio.resolve()), "-map", "0:v:0", "-map", "1:a:0",
                   "-vf", "fps=25,format=yuv420p", "-t", f"{frames/FPS:.2f}", "-c:v", "libx264",
                   "-preset", "veryfast", "-tune", "stillimage", "-crf", "18", "-threads:v", "4",
                   "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(sample)]
        subprocess.run(command, check=True)
        os.chmod(sample, 0o600)
        # Atomic publish to the requested local path; cannot overwrite a concurrently created file.
        os.link(sample, output)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("audio", "source", "target", "output"):
        parser.add_argument("--"+key, required=True, type=Path)
    for key in ("title", "artist"):
        parser.add_argument("--"+key, required=True)
    parser.add_argument("--assets", type=Path, default=ASSETS,
                        help="WatchZekal assets directory (defaults to the repository assets)")
    parser.add_argument("--theme", choices=("classic","halo","folio"), default="classic")
    parser.add_argument("--accent", choices=tuple(ACCENTS), default="teal")
    parser.add_argument("--motif", choices=MOTIFS, default="none")
    try:
        return run(parser.parse_args())
    except (ValueError, OSError, subprocess.SubprocessError) as e:
        print(f"render_watch: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
