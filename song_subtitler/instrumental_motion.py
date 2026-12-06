"""Music indicators during audible gaps between verified captions."""
from array import array
import math
import re
import subprocess
import sys

from PIL import Image, ImageDraw

OVERLAY_SIZE = (342, 108)
MIN_GAP_SECONDS = 5


def parse_intervals(value):
    """Validate manifest value; endpoints are absolute seconds in the recording."""
    if not isinstance(value, list) or len(value) > 12:
        raise ValueError("instrumental_motion must be a list of up to 12 [start, end] intervals")
    previous = 0.0
    intervals = []
    for span in value:
        if (not isinstance(span, list) or len(span) != 2 or
                any(type(x) not in (int, float) or not math.isfinite(x) for x in span)):
            raise ValueError("Instrumental intervals require two finite timestamps in seconds")
        start, end = span
        if start < previous or not MIN_GAP_SECONDS <= end - start <= 90:
            raise ValueError(f"Instrumental intervals must be ordered, disjoint, and {MIN_GAP_SECONDS}–90 seconds long")
        intervals.append([start, end])
        previous = end
    return intervals


def parse_motion(value):
    if isinstance(value, dict):
        if set(value) != {"intro"}:
            raise ValueError("An instrumental_motion object must contain only an intro interval list")
        return {"intro": parse_intervals(value["intro"])}
    return parse_intervals(value)


def check_intervals(intervals, cues, frame_at, audio_end=None, outro_start=None):
    spans = [(frame_at(math.ceil(1000 * start)), frame_at(math.floor(1000 * end))) for start, end in intervals]
    for start, end in spans:
        if any(start < frame_at(cue.end) and end > frame_at(cue.start) for cue in cues):
            raise ValueError("Instrumental motion intersects a subtitle; review the timestamps")
        if (audio_end is not None and end > audio_end) or (outro_start is not None and end > outro_start):
            raise ValueError("Instrumental motion must end before the audio or sponsor boundary")
    return spans


def uncovered(blocked, start, end):
    """Yield the gaps left by sorted, potentially overlapping blocked ranges."""
    for left, right in sorted(blocked):
        if start >= end or left >= end:
            break
        if left > start:
            yield start, left
        start = max(start, right)
    if start < end:
        yield start, end


def silent_spans(audio, fps, end):
    detected = subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-i", str(audio), "-vn",
         "-af", "silencedetect=noise=-43dB:duration=0.65", "-f", "null", "-"],
        check=True, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    spans = []
    start = None
    for edge, seconds in re.findall(r"silence_(start|end):\s*(-?[\d.]+)", detected.stderr):
        if edge == "start":
            start = max(0, math.floor(float(seconds) * fps))
        elif start is not None:
            spans.append((start, math.ceil(float(seconds) * fps)))
            start = None
    if start is not None:
        spans.append((start, end))
    return spans


def motion_spans(audio, motion, cues, frame_at, fps, audio_end, outro_start, intro_fade_frames):
    if isinstance(motion, list):
        return check_intervals(motion, cues, frame_at, audio_end, outro_start)

    intro = []
    first = frame_at(cues[0].start)
    if motion is not None:
        intro = check_intervals(motion["intro"], cues, frame_at, audio_end, outro_start)
        if any(end > first for _, end in intro):
            raise ValueError("instrumental_motion.intro must end before the first subtitle")
    blocked = [(frame_at(cue.start), frame_at(cue.end)) for cue in cues]
    blocked.append((max(0, first - intro_fade_frames), first))
    end = audio_end if outro_start is None else min(audio_end, outro_start)
    start = 0 if motion is None else first
    minimum = MIN_GAP_SECONDS * fps
    if not any(right - left >= minimum for left, right in uncovered(blocked, start, end)):
        return intro
    blocked.extend(silent_spans(audio, fps, end))
    return intro + [(left, right) for left, right in uncovered(blocked, start, end)
                    if right - left >= minimum]


def _smooth(value):
    v = max(0, min(1, value))
    return v*v*(3-2*v)


def _levels(audio, start, count, fps):
    rate = 8000
    raw = subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{start/fps:.2f}", "-i",
                                   str(audio), "-t", f"{count/fps:.2f}", "-vn", "-ac", "1",
                                   "-ar", str(rate), "-af", "asetpts=N/SR/TB", "-f", "s16le", "-"])
    data = array("h", raw)
    if sys.byteorder == "big":
        data.byteswap()
    step = rate // fps
    rms = [math.sqrt(sum(v*v for v in data[i*step:(i+1)*step]) / step) / 32768 for i in range(count)]
    smooth = [sum(rms[max(0, i-4):i+5]) / len(rms[max(0, i-4):i+5]) for i in range(count)]
    ordered = sorted(smooth)
    floor, high = ordered[round(.15*(count-1))], ordered[round(.94*(count-1))]
    return [max(0, min(1, (v-floor) / max(.035, high-floor))) * _smooth(v / .045) for v in smooth]


def overlay_graph(index, first, fps):
    """Place the first crest with the title field, later crests on the caption canvas."""
    at = f"{first/fps:.6f}"
    return (f"[{index}:v]fps={fps},format=rgba[crest];"
            f"[composite][crest]overlay=x='if(lt(t,{at}),946-w/2,(W-w)/2)':"
            f"y='if(lt(t,{at}),552-h/2,(H-h)/2)':eof_action=pass[v]")


def prepare_overlay(work, audio, spans, first_caption, fps, frames, *, audio_offset_frames=0):
    directory = work / "crest"
    directory.mkdir()
    transparent = Image.new("RGBA", (228, 72))
    transparent.resize(OVERLAY_SIZE).save(directory / "clear.png")
    lines = ["ffconcat version 1.0"]
    def append(key, count):
        lines.extend([f"file {key}.png", f"duration {count/fps:.2f}"])
    position = 0
    for start, end in spans:
        if start > position:
            append("clear", start-position)
        count = end-start
        for n, level in enumerate(_levels(audio, start - audio_offset_frames, count, fps)):
            time = n/fps
            reveal = _smooth(time/1.10) * _smooth((count/fps-time)/1.30)
            # Pale warm ink on caption artwork, dark green on bright title artwork.
            is_intro = start < first_caption
            rgb = (28, 53, 52) if is_intro else (234, 224, 207)
            alpha = round((.58 if is_intro else .67) * 255 * reveal)
            tile = transparent.copy()
            pen = ImageDraw.Draw(tile)
            for i in range(11):
                shape = math.sin(math.pi*(i+1)/12)**1.18
                wave = .45 + .55 * math.cos(.52*i - time*3.65)**2
                h = 3.3 + shape*(6+30*level)*wave
                x = 33+i*16
                pen.rounded_rectangle((x, 36-h/2, x+3, 36+h/2), 1.5, fill=(*rgb, alpha))
            key = f"cue-{start+n:08d}"
            tile.resize(OVERLAY_SIZE, Image.Resampling.LANCZOS).save(directory / (key+".png"), compress_level=1)
            append(key, 1)
        position = end
    if position < frames:
        append("clear", frames-position)
    lines.append("file clear.png")
    result = directory / "timeline.ffconcat"
    result.write_text("\n".join(lines)+"\n", encoding="ascii")
    return result
