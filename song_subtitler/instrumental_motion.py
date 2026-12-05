"""Small opt-in music indicators, only in reviewed lyric-free intervals."""
from array import array
import math
import subprocess
import sys

from PIL import Image, ImageDraw

OVERLAY_SIZE = (342, 108)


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
        if start < previous or not 8 <= end - start <= 90:
            raise ValueError("Instrumental intervals must be ordered, disjoint, and 8–90 seconds long")
        intervals.append([start, end])
        previous = end
    return intervals


def check_intervals(intervals, cues, frame_at, audio_end=None, outro_start=None):
    spans = [(frame_at(math.ceil(1000 * start)), frame_at(math.floor(1000 * end))) for start, end in intervals]
    for start, end in spans:
        if any(start < frame_at(cue.end) and end > frame_at(cue.start) for cue in cues):
            raise ValueError("Instrumental motion intersects a subtitle; review the timestamps")
        if (audio_end is not None and end > audio_end) or (outro_start is not None and end > outro_start):
            raise ValueError("Instrumental motion must end before the audio or sponsor boundary")
    return spans


def _smooth(value):
    v = max(0, min(1, value))
    return v*v*(3-2*v)


def _levels(audio, start, count, fps):
    rate = 8000
    raw = subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{start/fps:.2f}", "-i",
                                   str(audio), "-t", f"{count/fps:.2f}", "-vn", "-ac", "1",
                                   "-ar", str(rate), "-f", "s16le", "-"])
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
