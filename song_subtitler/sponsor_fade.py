"""Soft transition to the HTML sponsor, after cues and within the sponsor runtime."""


def fade_frames(seconds, fade_ms, fps):
    return min(round(fade_ms * fps / 1000), seconds * fps - 1)


def sponsor_filter(video_index, seconds, fps, *, backdrop_index=None, fade_count=0, tone="original", output="sponsor"):
    """Build the same sponsor section for full renders and ending-only updates."""
    frames = seconds * fps
    base = f"trim=end_frame={frames},fps={fps},format=yuv420p,setsar=1,setpts=PTS-STARTPTS"
    # Lower the light end of the card without scaling down its already dark lettering.
    grade = ",curves=all='0/0 0.34/0.34 0.65/0.61 1/0.86',format=yuv420p" if tone == "muted" else ""
    if not fade_count or backdrop_index is None:
        return f"[{video_index}:v]{base}{grade}[{output}]"
    duration = fade_count/fps
    # T is the sponsor's local timeline; smoothstep is evaluated only within the dissolve.
    u = f"(T/{duration:.4f})"
    expression = f"if(gte(T,{duration:.4f}),A,B+(A-B)*{u}*{u}*(3-2*{u}))"
    return (f"[{video_index}:v]{base}{grade}[sponsor_card];"
            f"[{backdrop_index}:v]{base}[sponsor_backdrop];"
            f"[sponsor_card][sponsor_backdrop]blend=all_expr='{expression}':shortest=1[{output}]")
