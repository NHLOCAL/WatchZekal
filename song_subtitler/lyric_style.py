"""Optional WatchZekal themes and bilingual readability checks."""
from PIL import Image, ImageDraw

ACCENTS = {
    "teal": (21, 109, 120), "amber": (118, 63, 35),
    "violet": (82, 65, 120), "blue": (32, 74, 126),
    "rose": (110, 53, 78), "olive": (65, 87, 47)
}

MOTIFS=("none","horizon","rings","ridge")

def background(theme, accent, size=(1280,720), intro=False, motif="none"):
    """Keep contrast in the text zone stable; colors are strongest at the edges."""
    w,h=size
    if theme == "night":
        return Image.new("RGB", size, "#201D1C")
    if theme == "paper":
        paper=(250,241,222)
        rgb=ACCENTS[accent]
        canvas=Image.new("RGB",size,paper)
        g=ImageDraw.Draw(canvas)
        tint=lambda weight: tuple(round(p*(1-weight)+c*weight) for p,c in zip(paper,rgb))
        # A low accent sweep, well below either caption row.
        g.ellipse((-w//5,h*91//100,w*6//5,h*124//100),fill=tint(.12))
        if not intro:
            g.line((w//2-26,h//2,w//2+26,h//2),fill=tint(.72),width=2)
        return canvas
    base=(9,15,25); rgb=ACCENTS[accent]; a=Image.new("RGB",(320,180),base)
    px=a.load()
    for y in range(180):
        for x in range(320):
            dx,dy=(x-159.5)/160,(y-89.5)/90
            edge=max(0,(abs(dx)-.42)/.58)**1.85
            end=.70+.30*abs(dy)
            pulse=.23 if intro else .19
            gain=pulse*edge*end*(.68+.32*(dy+1)/2)
            px[x,y]=tuple(round(a+gain*(b-a)) for a,b in zip(base,rgb))
    a=a.resize(size,Image.Resampling.BICUBIC)
    if motif!="none":
        overlay=Image.new("RGBA",size); g=ImageDraw.Draw(overlay)
        ink=(*rgb,48)
        if motif=="rings":
            for k in range(0,200,30):
                g.arc((-180-k,-205-k,273+k,260+k),19,119,fill=ink,width=2)
                g.arc((w-270-k,h-240-k,w+150+k,h+160+k),200,303,fill=ink,width=2)
        elif motif=="horizon":
            g.ellipse((w-209,h-200,w+71,h+80),fill=(*rgb,29))
            for n in range(4):
                g.line((w-278+n*17,h-116+n*18,w,h-116+n*18),fill=ink,width=2)
        elif motif=="ridge":
            for k in range(3):
                g.line([(0,h-106+18*k),(85,h-158+18*k),(170,h-102+18*k),(265,h-130+18*k),(360,h-62+18*k)],fill=ink,width=2)
        a=Image.alpha_composite(a.convert("RGBA"),overlay).convert("RGB")
    if theme=="folio" and not intro:
        d=ImageDraw.Draw(a)
        d.rounded_rectangle((76,124,w-76,h-100),radius=28,fill=(14,23,35),outline=(43,60,74),width=1)
    if not intro:
        d=ImageDraw.Draw(a)
        d.line((w//2-40,360,w//2+40,360),fill=tuple((d+80)//2 for d in rgb),width=2)
    return a

NO_BREAK_AFTER = set(
    "a an the to of in on for with and or my your our their from by at as into "
    "את של עם על אל בלי בין כמו בגלל מתוך לפני אחרי אצל לפי מן עבור כל "
    "דער די דאס א דעם פון מיט אן אין און צום".split()
)
NO_BREAK_BEFORE = {",", ".", ";", ":", "!", "?", "…", ")", "]", "}"}
COORDINATORS = {"and", "or", "but", "או", "וגם", "אבל", "און"}


def safest_break(paragraph, width_of, max_px):
    """Fit one/two lines; avoid stranding short connectors or splitting words."""
    words = paragraph.split()
    if not words:
        return []
    flat = " ".join(words)
    if width_of(flat) <= max_px:
        return [flat]
    choices = []
    for i in range(1, len(words)):
        a, b = " ".join(words[:i]), " ".join(words[i:])
        aw, bw = width_of(a), width_of(b)
        if max(aw, bw) > max_px:
            continue
        left = words[i-1].casefold().strip(".,;:!?׳״'“”")
        right = words[i].casefold().strip(".,;:!?׳״'“”")
        # Never strand an opener or begin with standalone closing punctuation.
        if a.endswith(("(", "[", "{", "־", "“")) or b[0] in NO_BREAK_BEFORE:
            continue
        sticky = left in NO_BREAK_AFTER and not a.endswith((",", ";", ":"))
        balance = abs(aw-bw) / max_px
        clause = -.35 if a.endswith((",", ":", ";", "—", "?", "!")) else 0
        modifier = -.12 if right in COORDINATORS else 0
        orphan = .55 if min(i, len(words)-i) == 1 and len(words) >= 4 else 0
        choices.append((sticky, balance + clause + modifier + orphan, i, a, b))
    return list(min(choices)[-2:]) if choices else None


def reading_flags(source, target, seconds, source_rows, target_rows):
    """Heuristics for editorial review, not accessibility compliance cutoffs."""
    rs=[]
    if not 1.2<=seconds<=7:rs.append("cue_duration")
    if target_rows+source_rows>2:rs.append("three_or_more_visible_lines")
    if seconds>0 and len(" ".join(target.split()))/seconds>17:rs.append("hebrew_above_17_cps")
    if seconds>0 and (len(" ".join(target.split()))+len(" ".join(source.split())))/seconds>25:rs.append("dual_above_25_cps")
    return rs
