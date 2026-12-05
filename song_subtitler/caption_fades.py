"""Eased caption edges without retiming, dimming dense passages, or crossfading text."""

from PIL import Image


def fade_frames(cue_frames, blank_frames, profile, fps):
    """Only spend a small fraction of a readable cue on each fade."""
    frame_ms = 1000 / fps
    if cue_frames * frame_ms < 1000 or blank_frames * frame_ms < profile["min_gap_ms"]:
        return 0
    count = min(int(profile["max_ms"] / frame_ms), blank_frames // 2, cue_frames // 7)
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


def render_edges(work, sequence, profile, fps):
    """Splice temporary PNG frames; sum of all segment lengths stays unchanged."""
    plan = list(plan_edges(sequence, profile, fps))
    opening = intro_frames(sequence, profile, fps)
    if not opening and not any(up or down for _, _, up, down in plan):
        return sequence
    with Image.open(work / "blank.png") as original:
        blank = original.convert("RGB")
    result = []
    for key, count, up, down in plan:
        if key == "intro" and opening:
            with Image.open(work / "intro.png") as original:
                intro = original.convert("RGB")
            result.append((key, count-opening))
            for n in range(opening):
                u = (n+1)/opening
                name = f"intro_dissolve_{n:02d}"
                blend = Image.blend(intro, blank, u*u*(3-2*u))
                blend.save(work / (name+".png"), compress_level=1)
                result.append((name, 1))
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
