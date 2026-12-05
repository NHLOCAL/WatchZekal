"""Eased caption edges without retiming, dimming dense passages, or crossfading text."""

from PIL import Image


def fade_frames(cue_frames, blank_frames, profile, fps):
    """Only spend a small fraction of a readable cue on each fade."""
    frame_ms = 1000 / fps
    if cue_frames * frame_ms < 1000 or blank_frames * frame_ms < profile["min_gap_ms"]:
        return 0
    count = min(int(profile["max_ms"] / frame_ms), blank_frames // 2, cue_frames // 7)
    return count if count >= 2 else 0


def plan_edges(sequence, profile, fps):
    for i, (key, count) in enumerate(sequence):
        before = sequence[i-1][1] if i and sequence[i-1][0] == "blank" else 0
        after = sequence[i+1][1] if i+1 < len(sequence) and sequence[i+1][0] == "blank" else 0
        if key.startswith("cue_"):
            yield key, count, fade_frames(count, before, profile, fps), fade_frames(count, after, profile, fps)
        else:
            yield key, count, 0, 0


def _eased_alpha(index, total):
    u = (index+1) / (total+1)
    return .17 + .83*u*u*(3-2*u)


def render_edges(work, sequence, profile, fps):
    """Splice temporary PNG frames; sum of all segment lengths stays unchanged."""
    plan = list(plan_edges(sequence, profile, fps))
    if not any(up or down for _, _, up, down in plan):
        return sequence
    with Image.open(work / "blank.png") as original:
        blank = original.convert("RGB")
    result = []
    for key, count, up, down in plan:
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
