#!/usr/bin/env python3
"""Burn paired SRT cues into a private WatchZekal 720p MP4.

Requires Pillow with RAQM (HarfBuzz/FriBidi), ffmpeg, ffprobe and WatchZekal assets.
Rules: strictly paired cue IDs/times; latest start wins overlaps without flicker;
uncovered time after the intro uses the subtitle background.
"""
import argparse
from dataclasses import replace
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

from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageStat, features

from song_style import load_style
from caption_typography import CaptionBackdrop, CaptionTypography, shared_caption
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


def read_srt(path, *, lyric_punctuation=False):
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
        if lyric_punctuation:
            from lyric_punctuation import normalize_lyric_text
            cue_text = normalize_lyric_text(cue_text)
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
    def __init__(self, assets, work, theme="classic", accent="teal", motif="none", intro_image=None, title_font=None, intro_baked=False, strict_two_lines=False, caption_image=None, caption_blur=False, style=None):
        self.assets = assets
        self.work = work
        self.cache = {}
        self.theme, self.accent, self.motif = theme, accent, motif
        self.intro_image = intro_image
        self.caption_image = caption_image
        self.caption_type = CaptionTypography(assets, style=style) if theme == "night" else None
        self.sub_bg = self.background("subtitle.jpg")
        self.backdrop = CaptionBackdrop(self.sub_bg, style) if caption_blur else None
        self.title_font = title_font
        self.intro_baked = intro_baked
        self.strict_two_lines = strict_two_lines
        self.intro_bg = self.background("intro.jpg")

    def asset(self, name, subdir):
        candidate = self.assets / subdir / name
        return candidate if candidate.is_file() else self.assets / name

    def background(self, name):
        if name == "subtitle.jpg" and self.caption_image is not None:
            with Image.open(self.caption_image) as art:
                return ImageOps.fit(ImageOps.exif_transpose(art).convert("RGB"), (W, H), Image.Resampling.LANCZOS)
        if name == "intro.jpg" and self.intro_image is not None:
            with Image.open(self.intro_image) as image:
                photo = ImageOps.fit(ImageOps.exif_transpose(image).convert("RGB"), (W, H), Image.Resampling.LANCZOS)
            if self.intro_baked:
                return photo
            # More shade under the words than at the edges; preserve image detail.
            shade = Image.new("L", (1, H))
            shade.putdata([round(102 + 82 * max(0, 1 - abs(y - 390) / 235)) for y in range(H)])
            return Image.composite(Image.new("RGB", (W, H), "#090F19"), photo, shade.resize((W, H)))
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
            logical=unicodedata.normalize("NFKC",text).translate(YIDDISH_LIGATURES)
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
            if failed:return None
        else:
            wrapped=wrap(text,font,draw,style.stroke,default)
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
        separate_ink = self.backdrop and upper is not None and not intro
        frame = (Image.new("RGBA", (W, H)) if separate_ink else
                 (self.intro_bg if intro else self.sub_bg).copy())

        def save():
            if separate_ink:
                self.backdrop.save_cue(self.work, name, frame)
            else:
                frame.save(self.work / (name+".png"), compress_level=1)

        if upper is not None and not intro and self.caption_type:
            draw = ImageDraw.Draw(frame)
            self.caption_type.draw_pair(draw, upper, lower)
            save()
            return
        if upper is not None and not (intro and self.intro_baked):
            draw = ImageDraw.Draw(frame)
            styles = (TITLE, ARTIST) if intro else (SOURCE, TARGET)
            if self.theme!="classic":
                styles=(Style("Alef-Bold.ttf",88,"#F7F9F9","#090F19",0),
                        Style("Assistant-Regular.ttf",58,"#CFE2E5","#090F19",0)) if intro else (
                        Style("Assistant-Bold.ttf",62,"#F7F9F9","#090F19",0),
                        Style("Assistant-Regular.ttf",60,"#D8E9EB","#090F19",0))
            if self.theme in {"paper", "night"}:
                palette = ("#472B2A", "#2B4541") if self.theme == "paper" else ("#FFF0D8", "#C9E9E3")
                styles = tuple(replace(style, fill=color, outline=color, stroke=0)
                               for style, color in zip(styles, palette))
            if intro and self.title_font is not None:
                styles = (replace(styles[0], font=str(self.title_font)), styles[1])
            if intro and self.intro_image is not None:
                styles = tuple(replace(style, fill="#F7F9F9", outline="#090F19", stroke=1) for style in styles)
            sy = 40
            gap = 15
            top, bottom = 50, H-60
            strict = self.strict_two_lines and not intro
            scales = (1,) if strict else (1, .95, .90, .85, .80, .75, .70, .65)
            if not intro and shared_caption(upper, lower):
                for scale in scales:
                    block = self.layout(draw, lower, styles[1], "rtl", scale)
                    if block and (not strict or len(block[1]) == 1):
                        height = self.extent(block, gap)
                        if height <= min(150, bottom-top):
                            self.paint(draw, block, round((H-height)/2), gap)
                            save()
                            return
                raise ValueError(f"{name}: shared subtitle does not fit the safe zone")
            for scale in scales:
                a = self.layout(draw, upper, styles[0], "rtl", scale)
                b = self.layout(draw, lower, styles[1], "rtl", scale)
                if a is None or b is None:
                    continue
                if strict and (len(a[1]) != 1 or len(b[1]) != 1):
                    continue
                ah, bh = self.extent(a, gap), self.extent(b, gap)
                total = ah + sy + bh
                if total <= bottom-top and (self.theme=="classic" or max(len(a[1]),len(b[1]))<=2):
                    break
            else:
                if strict:
                    raise ValueError(f"{name}: each language must fit one visible row at the theme’s nominal font size; split the paired cue at a reviewed boundary")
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
        save()


def frame_at(time_ms):
    return (time_ms + FRAME_MS - 1) // FRAME_MS


DEFAULT_OUTRO_SECONDS = 3.5
OUTRO_SETTLE_FRAMES = 15


def prepare_outro(work, image_path, frame_count):
    """Prepare a few eased fade frames, then hold the unmodified credit card."""
    with Image.open(image_path) as art:
        card = ImageOps.fit(ImageOps.exif_transpose(art).convert("RGB"), (W, H), Image.Resampling.LANCZOS)
    card.save(work / "outro.png", compress_level=1)
    # Derive the opening background from the prepared artwork, not the song theme.
    corners = ((0, 0), (W - 24, 0), (0, H - 24), (W - 24, H - 24))
    samples = [ImageStat.Stat(card.crop((x, y, x + 24, y + 24))).median for x, y in corners]
    color = tuple(round(sum(sorted(channel)[1:3]) / 2) for channel in zip(*samples))
    background = Image.new("RGB", card.size, color)
    fade_frames = min(OUTRO_SETTLE_FRAMES, frame_count - 1)
    frames = []
    for n in range(fade_frames):
        t = n / fade_frames
        alpha = t * t * (3 - 2 * t)
        key = f"outro_fade_{n:02d}"
        Image.blend(background, card, alpha).save(work / (key + ".png"), compress_level=1)
        frames.append((key, 1))
    return frames + [("outro", frame_count - fade_frames)]


def intro_lead_in(cues, settings):
    """Frame-aligned presentation pad for songs with very little natural intro."""
    if settings["threshold_ms"] == 0 or cues[0].start >= settings["threshold_ms"]:
        return 0
    return frame_at(settings["lead_in_ms"])


def outro_timing(cues, audio_frame_count, seconds, *, max_audio_overlap=None,
                 near_end_threshold_ms=0, post_song_pause_ms=0):
    """Return card start and total frames without moving any original cue."""
    if not math.isfinite(seconds) or not 1 <= seconds <= 30:
        raise ValueError("outro duration must be between 1 and 30 seconds")
    minimum = math.ceil(seconds * FPS)
    last_end = max(cue.end for cue in cues)
    last_caption = frame_at(last_end)
    if (near_end_threshold_ms and post_song_pause_ms
            and audio_frame_count * FRAME_MS - last_end <= near_end_threshold_ms):
        # Keep plain lyric art, in silence, after both the final cue and the audio.
        start = max(audio_frame_count, last_caption) + frame_at(post_song_pause_ms)
        return start, start + minimum
    overlap = minimum if max_audio_overlap is None else min(minimum, max_audio_overlap * FPS)
    start = max(last_caption, audio_frame_count - overlap)
    return start, max(audio_frame_count, start + minimum)


def configured_outro_timing(cues, audio_end, style, motion, still, seconds=None):
    if motion:
        sponsor = style["sponsor"]
        return outro_timing(cues, audio_end, sponsor["seconds"],
                            max_audio_overlap=sponsor["audio_overlap_seconds"],
                            near_end_threshold_ms=sponsor["near_end_threshold_ms"],
                            post_song_pause_ms=sponsor["post_song_pause_ms"])
    if still:
        return outro_timing(cues, audio_end, DEFAULT_OUTRO_SECONDS if seconds is None else seconds)
    return None, audio_end


def timeline(cues, frame_count, outro_start=None):
    starts = [frame_at(c.start) for c in cues]
    ends = [frame_at(c.end) for c in cues]
    cuts = sorted({0, frame_count} | {t for t in starts+ends if 0 < t < frame_count})
    if outro_start is not None and 0 < outro_start < frame_count:
        cuts = sorted(set(cuts) | {outro_start})
    result = []
    for start, end in zip(cuts, cuts[1:]):
        if outro_start is not None and start >= outro_start:
            key = "outro"
        elif start < starts[0]:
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


def validate_outro_video(path, seconds):
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-count_frames", "-show_entries",
         "stream=codec_type,width,height,avg_frame_rate,nb_read_frames",
         "-of", "json", str(path.resolve())],
        check=True, capture_output=True, text=True,
    )
    streams = json.loads(probe.stdout).get("streams", [])
    if len(streams) != 1 or streams[0].get("codec_type") != "video":
        raise ValueError("Sponsor must contain exactly one video stream and no audio.")
    video = streams[0]
    required = (W, H, f"{FPS}/1", str(seconds * FPS))
    values = tuple(video.get(k) for k in ("width", "height", "avg_frame_rate", "nb_read_frames"))
    if values != required:
        raise ValueError(f"Sponsor must be exactly 1280×720, 25 fps and {seconds} s.")


def run(args):
    if not features.check("raqm"):
        raise ValueError("Pillow must include RAQM for correct Hebrew/Yiddish shaping")
    if args.intro_baked and (args.intro_image is None or args.title_font is not None):
        raise ValueError("--intro-baked requires --intro-image and cannot be combined with --title-font")
    inputs = [p.resolve() for p in (args.audio, args.source, args.target)]
    style = load_style(json.loads(args.style_json) if getattr(args, "style_json", None) else None)
    motion_seconds = style["sponsor"]["seconds"]
    outro_video = getattr(args, "outro_video", None)
    outro_audio = getattr(args, "outro_audio", None)
    outro_html = getattr(args, "outro_html", False)
    caption_blur = getattr(args, "caption_blur", False)
    if caption_blur and args.caption_image is None:
        raise ValueError("--caption-blur requires --caption-image")
    motion = outro_html or outro_video is not None
    if outro_audio is not None and not motion:
        raise ValueError("--outro-audio requires a motion sponsor")
    use_default_music = motion and outro_audio is None
    if use_default_music:
        from sponsor import MUSIC
        outro_audio = MUSIC
    if args.outro_seconds is not None and args.outro_image is None and not motion:
        raise ValueError("--outro-seconds requires an outro asset")
    if sum((args.outro_image is not None, outro_video is not None, bool(outro_html))) > 1:
        raise ValueError("Choose only one outro asset")
    if motion and args.outro_seconds not in (None, motion_seconds):
        raise ValueError("--outro-seconds conflicts with the motion sponsor duration in the profile")
    inputs += [p.resolve() for p in (args.intro_image, args.title_font, args.outro_image, outro_video, outro_audio, args.caption_image) if p is not None]
    output = args.output.resolve()
    if output in inputs:
        raise ValueError("output must not overwrite an input")
    if output.exists():
        raise ValueError("output already exists")
    src, dst = (read_srt(path, lyric_punctuation=True) for path in (args.source, args.target))
    if [(c.num, c.start, c.end) for c in src] != [(c.num, c.start, c.end) for c in dst]:
        raise ValueError("SRT cue IDs and start/end timestamps must match exactly")
    audio_frame_count = frames = audio_frames(args.audio)
    for cue in src:
        if frame_at(cue.start) >= min(frames, frame_at(cue.end)):
            raise ValueError(f"cue {cue.num} starts after the audio or is not visible at 25 fps")
        if cue.end > frames*FRAME_MS+250:
            raise ValueError(f"cue {cue.num} ends more than 250 ms beyond the audio")
    if outro_html:
        from sponsor import sponsor_video
        outro_video = sponsor_video(motion_seconds)
    if outro_video is not None:
        if not outro_html:
            validate_outro_video(outro_video, motion_seconds)
    outro_start, frames = configured_outro_timing(src, audio_frame_count, style, motion,
                                                   args.outro_image, args.outro_seconds)
    from instrumental_motion import parse_motion, motion_spans, prepare_overlay, overlay_graph
    raw_motion = getattr(args, "instrumental_motion", None)
    windows = parse_motion(json.loads(raw_motion)) if raw_motion is not None else None
    spans = motion_spans(args.audio, windows, src, frame_at, FPS, audio_frame_count, outro_start,
                         frame_at(style["caption_fades"]["intro_ms"]))
    lead_frames = intro_lead_in(src, style["short_intro"])
    lead_ms = lead_frames * FRAME_MS
    if lead_frames:
        src, dst = ([replace(c, start=c.start + lead_ms, end=c.end + lead_ms) for c in track]
                    for track in (src, dst))
        spans = [(start + lead_frames, end + lead_frames) for start, end in spans]
        audio_frame_count += lead_frames
        frames += lead_frames
        if outro_start is not None:
            outro_start += lead_frames
    if outro_audio is not None:
        music_start = outro_start if use_default_music else max(outro_start, audio_frame_count)
        music_duration = min(audio_frames(outro_audio), frames - music_start)
        if not use_default_music:
            music_duration = min(5 * FPS, music_duration)
    overlap_count = 0
    prev_end = 0
    for cue in src:
        overlap_count += cue.start < prev_end
        prev_end = max(prev_end, cue.end)
    if overlap_count:
        print(f"{overlap_count} overlapping cues; latest start wins, earlier cue resumes if still active.", file=sys.stderr)
    with tempfile.TemporaryDirectory(prefix=".watch-render-", dir=output.parent) as temp:
        work = Path(temp)
        r = Renderer(args.assets, work, args.theme, args.accent, args.motif, args.intro_image, args.title_font, args.intro_baked, args.strict_two_lines, args.caption_image, caption_blur, style)
        seq = timeline(src, outro_start if outro_video else frames, None if outro_video else outro_start)
        from caption_fades import intro_frames, render_edges
        from sponsor_fade import fade_frames, sponsor_audio_filter, sponsor_filter
        sponsor_fade = fade_frames(motion_seconds, style["sponsor"]["fade_ms"], FPS) if outro_video else 0
        required = {key for key, _ in seq}
        if "intro" in required:
            r.frame("intro", args.title, args.artist, intro=True)
        if "blank" in required or sponsor_fade or intro_frames(seq, style["caption_fades"], FPS):
            r.frame("blank")
        if "outro" in required:
            seq = seq[:-1] + prepare_outro(work, args.outro_image, seq[-1][1])
        for a,b in zip(src, dst):
            key = f"cue_{a.num}"
            if key in required:
                r.frame(key, a.text, b.text, duration=(a.end-a.start)/1000)
        seq = render_edges(work, seq, style["caption_fades"], FPS, backdrop=r.backdrop)
        # Sparse PNG timestamps: only cue changes and eased edges need new images.
        lines = ["ffconcat version 1.0"]
        for key, count in seq:
            lines += [f"file {key}.png", f"duration {count/FPS:.2f}"]
        lines.append(f"file {seq[-1][0]}.png")
        stream = work/"timeline.ffconcat"
        stream.write_text("\n".join(lines)+"\n", encoding="ascii")
        sample = work/"render.mp4"
        command = ["ffmpeg", "-nostdin", "-v", "error", "-f", "concat", "-safe", "1",
                   "-i", str(stream), "-i", str(args.audio.resolve())]
        filters = None
        composite = "composite" if spans else "v"
        if outro_video is not None:
            filters = (
                f"[0:v]fps=25,tpad=stop_mode=clone:stop=1,format=yuv420p,trim=end_frame={outro_start},setsar=1,setpts=PTS-STARTPTS[body];"
                + sponsor_filter(2, motion_seconds, FPS, backdrop_index=3 if sponsor_fade else None,
                                 fade_count=sponsor_fade, tone=style["sponsor"]["tone"]) + ";"
                + f"[body][sponsor]concat=n=2:v=1:a=0,fps=25[{composite}]"
            )
            command += ["-i", str(outro_video.resolve())]
            if sponsor_fade:
                command += ["-loop", "1", "-framerate", str(FPS), "-i", str(work / "blank.png")]
        if spans:
            first = frame_at(src[0].start)
            overlay = prepare_overlay(work, args.audio.resolve(), spans, first, FPS, frames,
                                      audio_offset_frames=lead_frames)
            command += ["-f", "concat", "-safe", "1", "-i", str(overlay)]
            filters = (filters or "[0:v]fps=25,format=yuv420p[composite]") + ";" + overlay_graph(
                (3 + bool(sponsor_fade)) if outro_video is not None else 2, first, FPS)
        audio_output = "1:a:0"
        if outro_audio is not None and music_duration > 0:
            audio_index = command.count("-i")
            command += ["-i", str(outro_audio.resolve())]
            filters += ";" + sponsor_audio_filter(
                audio_index, start=music_start, duration=music_duration, lead_ms=lead_ms, fps=FPS,
                fades=(1.5, 2.0) if use_default_music else (0.35, 0.65),
                overlap_seconds=max(0, audio_frame_count - music_start) / FPS,
            )
            audio_output = "[a]"
        if filters:
            command += ["-filter_complex_threads", "1", "-filter_complex", filters, "-map", "[v]", "-map", audio_output]
        else:
            command += ["-map", "0:v:0", "-map", "1:a:0", "-vf", "fps=25,format=yuv420p"]
        command += ["-t", f"{frames/FPS:.2f}", "-c:v", "libx264", "-preset", "veryfast",
                    "-tune", "stillimage", "-crf", "18", "-threads:v", "4",
                    "-c:a", "aac", "-b:a", "192k"]
        audio_filters = []
        if lead_frames:
            audio_filters.append(f"adelay={lead_ms}:all=1")
        if frames > audio_frame_count:
            audio_filters.append("apad")
        if audio_filters and audio_output == "1:a:0":
            command += ["-af", ",".join(audio_filters)]
        command += ["-movflags", "+faststart", str(sample)]
        subprocess.run(command, check=True)
        if use_default_music:
            from sponsor_fade import verify_sponsor_audio
            verify_sponsor_audio(sample, music_start / FPS, music_duration / FPS)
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
    parser.add_argument("--theme", choices=("classic","halo","folio","paper","night"), default="classic")
    parser.add_argument("--accent", choices=tuple(ACCENTS), default="teal")
    parser.add_argument("--motif", choices=MOTIFS, default="none")
    parser.add_argument("--strict-two-lines", action="store_true", help="Require one visible subtitle row per language at nominal size")
    parser.add_argument("--caption-image", type=Path, help="Local prepared, contrast-controlled background for the lyric frames only")
    parser.add_argument("--style-json", help=argparse.SUPPRESS)
    parser.add_argument("--caption-blur", action="store_true", help="Feather and smoothly resize local contrast behind the words on --caption-image")
    parser.add_argument("--outro-html", action="store_true", help="Render the approved local HTML sponsor when absent from cache")
    parser.add_argument("--outro-video", type=Path, help="Local 25 fps motion sponsor without audio")
    parser.add_argument("--outro-audio", type=Path, help="Local music for the motion sponsor after the original song")
    parser.add_argument("--outro-image", type=Path, help="Local prepared credit card; begins after the last subtitle")
    parser.add_argument("--outro-seconds", type=float, help="Minimum seconds to show the credit card (default: 3.5; range: 1–30)")
    parser.add_argument("--instrumental-motion", help="Override automatic music motion with a JSON interval list or an intro object")
    parser.add_argument("--intro-image", type=Path, help="Local per-song opener background; only visible before the first cue")
    parser.add_argument("--intro-baked", action="store_true", help="Use prepared title artwork as-is, with fit/crop only; requires --intro-image")
    parser.add_argument("--title-font", type=lambda p:Path(p).resolve(), help="Optional local title font (e.g. a serif TTF; include glyphs required by the title)")
    try:
        return run(parser.parse_args())
    except (ValueError, OSError, subprocess.SubprocessError) as e:
        print(f"render_watch: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
