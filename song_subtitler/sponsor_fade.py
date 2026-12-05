"""Soft transition to the HTML sponsor, after cues and within the sponsor runtime."""


def fade_frames(seconds, fade_ms, fps):
    return min(round(fade_ms * fps / 1000), seconds * fps - 1)


def sponsor_filter(video_index, seconds, fps, *, backdrop_index=None, fade_count=0, output="sponsor"):
    """Build the same sponsor section for full renders and ending-only updates."""
    frames = seconds * fps
    base = f"trim=end_frame={frames},fps={fps},format=yuv420p,setsar=1,setpts=PTS-STARTPTS"
    if not fade_count or backdrop_index is None:
        return f"[{video_index}:v]{base}[{output}]"
    duration = fade_count/fps
    # T is the sponsor's local timeline; smoothstep is evaluated only within the dissolve.
    u = f"(T/{duration:.4f})"
    expression = f"if(gte(T,{duration:.4f}),A,B+(A-B)*{u}*{u}*(3-2*{u}))"
    return (f"[{video_index}:v]{base}[sponsor_card];"
            f"[{backdrop_index}:v]{base}[sponsor_backdrop];"
            f"[sponsor_card][sponsor_backdrop]blend=all_expr='{expression}':shortest=1[{output}]")
