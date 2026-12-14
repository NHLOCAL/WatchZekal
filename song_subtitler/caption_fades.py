"""Eased caption edges without retiming, dimming dense passages, or crossfading text."""

from functools import lru_cache

from PIL import Image, ImageChops


def fade_frames(cue_frames, blank_frames, profile, fps):
    """Only spend a small fraction of a readable cue on each fade."""
    frame_ms = 1000 / fps
    if cue_frames * frame_ms < 1000 or blank_frames * frame_ms < profile["min_gap_ms"]:
        return 0
    count = min(int(profile["max_ms"] / frame_ms), blank_frames // 2, cue_frames // 6)
    return count if count >= 2 else 0


def intro_frames(sequence, profile, fps):
    """Leave a readable hold; never move the first subtitle to make room."""
    if len(sequence) < 2 or sequence[0][0] != "intro" or not sequence[1][0].startswith("cue_"):
        return 0
    count = sequence[0][1]
    about = min(int(profile.get("intro_ms", 0) * fps / 1000), count // 2, count - round(.72*fps))
    return about if about >= 4 else 0


def plan_edges(sequence, profile, fps):
    opening = intro_frames(sequence, profile, fps)

    for i, (key, count) in enumerate(sequence):
        before = sequence[i-1][1] if i and sequence[i-1][0] == "blank" else 0
        after = sequence[i+1][1] if i+1 < len(sequence) and sequence[i+1][0] == "blank" else 0
        if key.startswith("cue_"):
            up = fade_frames(count, before, profile, fps)
            if opening and i == 1 and count >= fps:
                up = min(4, count // 9, int(profile["max_ms"] * fps / 1000))
            yield key, count, up, fade_frames(count, after, profile, fps)
        else:
            yield key, count, 0, 0


def _eased_alpha(index, total):
    u = (index+1) / (total+1)
    return .17 + .83*u*u*(3-2*u)


def _panel_track(sequence, bounds, fps):
    """Interpolate plates, never text. Only store geometry for each frame."""
    track, cues = [], []
    for key, count in sequence:
        box = bounds.get(key)
        if box:
            cues.append((len(track), len(track)+count, box))
        track.extend([(box, box, 0)] * count)

    def bridge(start, end, a, b):
        length = min(end-start, round(.4*fps))
        left = start + (end-start-length)//2
        right = left + length
        track[start:left] = [(a, a, 0)] * (left-start)
        track[right:end] = [(b, b, 0)] * (end-right)
        for n in range(length):
            u = (n+1)/(length+1)
            track[left+n] = (a, b, u*u*(3-2*u))

    span = round(.4*fps)
    for (start, end, a), (following, stop, b) in zip(cues, cues[1:]):
        gap = following-end
        if gap > 2*fps:
            bridge(end, end+span, a, None)
            bridge(following-span, following, None, b)
        elif gap >= span:
            bridge(end, following, a, b)
        else:
            # Cover both blocks at the cut. Grow before wider text, shrink after it.
            cover = (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))
            middle = end + gap//2
            half = (span-gap+1)//2
            bridge(end-min(half,(end-start)//2), middle, a, cover)
            bridge(middle, following+min(half,(stop-following)//2), cover, b)
    if cues:
        _, end, box = cues[-1]
        bridge(end, min(len(track), end+span), box, None)
    return track


def _render_panels(work, sequence, plan, opening, fps, backdrop):
    track = _panel_track(sequence, backdrop.bounds, fps)
    background = lru_cache(maxsize=4)(backdrop.background)
    result, saved = [], {}

    @lru_cache(maxsize=4)
    def steps(a, b):
        # Skip redundant PNGs when the change on dark art is imperceptible.
        diff = ImageChops.difference(background(a), background(b))
        peak = max(high for _, high in diff.getextrema())
        return max(1, (peak+1)//2)

    offset = 0
    for key, count, up, down in plan:
        start, offset = offset, offset+count
        if key == "intro" and opening:
            with Image.open(work / "intro.png") as original:
                intro = original.convert("RGB")
            blank = background(track[offset][0])
            result.extend(_dissolve(work, intro, blank, count, opening))
            continue
        if key != "blank" and key not in backdrop.bounds:
            result.append((key, count))
            continue
        box = backdrop.bounds.get(key)
        ink = None
        for n in range(count):
            a, b, u = track[start+n]
            if a != b:
                levels = steps(a, b)
                u = round(u*levels)/levels
            if a == b or u in (0, 1):
                a = b = b if u else a
                u = 0
            alpha = (_eased_alpha(n, up) if n < up else
                     _eased_alpha(count-1-n, down) if n >= count-down else 1)
            state = (key, a, b, u, alpha)
            if a == b == box and alpha == 1:
                name = key
            elif state in saved:
                name = saved[state]
            else:
                name = saved[state] = f"panel_{len(saved)}"
                base = background(a)
                if u:
                    base = Image.blend(base, background(b), u)
                if box:
                    if ink is None:
                        with Image.open(work / f"{key}_ink.png") as image:
                            ink = image.convert("RGBA")
                    base = base.copy()
                    base.paste(ink, box, ink.getchannel("A").point(lambda x: round(x*alpha)))
                base.save(work / f"{name}.png", compress_level=1)
            if result and result[-1][0] == name:
                result[-1] = (name, result[-1][1]+1)
            else:
                result.append((name, 1))
    return result


def _dissolve(work, intro, blank, count, opening):
    yield "intro", count-opening
    for n in range(opening):
        u = (n+1)/opening
        name = f"intro_dissolve_{n:02d}"
        blend = Image.blend(intro, blank, u*u*(3-2*u))
        blend.save(work / (name+".png"), compress_level=1)
        yield name, 1


def render_edges(work, sequence, profile, fps, *, backdrop=None):
    """Splice temporary PNG frames; sum of all segment lengths stays unchanged."""
    plan = list(plan_edges(sequence, profile, fps))
    opening = intro_frames(sequence, profile, fps)
    if backdrop is not None:
        return _render_panels(work, sequence, plan, opening, fps, backdrop)
    if not opening and not any(up or down for _, _, up, down in plan):
        return sequence
    with Image.open(work / "blank.png") as original:
        blank = original.convert("RGB")
    result = []
    for key, count, up, down in plan:
        if key == "intro" and opening:
            with Image.open(work / "intro.png") as original:
                intro = original.convert("RGB")
            result.extend(_dissolve(work, intro, blank, count, opening))
            continue
        if not (up or down):
            result.append((key, count))
            continue
        with Image.open(work / f"{key}.png") as original:
            caption = original.convert("RGB")
        for edge, length, indices in (
            ("in", up, range(up)), ("out", down, range(down-1, -1, -1)),
        ):
            if edge == "out":
                result.append((key, count-up-down))
            for n, alpha_index in enumerate(indices):
                name = f"{key}_fade_{edge}_{n:02d}"
                blend = Image.blend(blank, caption, _eased_alpha(alpha_index, length))
                blend.save(work / (name+".png"), compress_level=1)
                result.append((name, 1))
    return result
