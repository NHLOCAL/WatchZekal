"""Soft transition to the HTML sponsor, after cues and within the sponsor runtime."""


def fade_frames(seconds, fade_ms, fps):
    return min(round(fade_ms * fps / 1000), seconds * fps - 1)


def sponsor_audio_filter(index, *, start, duration, lead_ms, fps):
    """Place a short music cue in the available sponsor time after the song."""
    seconds = duration / fps
    fade_in = min(0.35, seconds / 3)
    fade_out = min(0.65, seconds / 3)
    delay_ms = round(start * 1000 / fps)
    song_delay = f"adelay={lead_ms}:all=1," if lead_ms else ""
    return (
        f"[1:a:0]{song_delay}apad[song];"
        f"[{index}:a:0]atrim=duration={seconds:.3f},asetpts=PTS-STARTPTS,volume=-10dB,"
        f"afade=t=in:d={fade_in:.3f},afade=t=out:st={seconds-fade_out:.3f}:d={fade_out:.3f},"
        f"adelay={delay_ms}:all=1[bed];"
        "[song][bed]amix=inputs=2:duration=first:normalize=0[a]"
    )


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
