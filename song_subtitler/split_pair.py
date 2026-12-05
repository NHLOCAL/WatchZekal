#!/usr/bin/env python3
"""Split matched SRT pairs into one shaped Noto row per active language.

Uses reviewed word boundaries and exact raw SRT cue starts when the source
tokens on both sides match. Otherwise the internal time is an explicitly marked
estimate, distributed by source syllable-like weights. Parent cue times,
words, and order are conserved. Display punctuation is applied only at export.
This is not a forced aligner.
"""
from __future__ import annotations

import argparse
from array import array
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache
import json
import math
from pathlib import Path
import re
from statistics import median
import subprocess
import sys

from lyric_punctuation import normalize_lyric_text
from caption_typography import CaptionTypography, MAX_WIDTH, direction, normalize as norm

TS = r"(\d{2,}):(\d{2}):(\d{2})[,.](\d{3})"
HEADER = re.compile(rf"^{TS}\s*-->\s*{TS}(?:\s+.*)?$")
NO_END = {"a","an","the","to","at","of","by","in","on","for","with","without","through","from","and","or","my","your","our","their","his","her","its","is","are","was","were","be","been","being","have","has","had","must","can","could","will","would","should","i'm","you're","we're","they're","he's","she's","it's","i've","we've","you've","they've","i'll","you'll","we'll","they'll","can't","don't","doesn't","didn't","won't","isn't","את","של","עם","על","אל","בלי","בין","עד","וגם","כל","חסר","חסרת","חסרי","מלך","בכל","דער","די","דאס","דאָס","א","אַ","דעם","פון","פֿון","מיט","אן","אין","אויף","און","צום"}
CONNECT = {"and","or","but","yet","because","while","when","then","אבל","כי","או","אז","וגם","און","אבער","אָבער","ווען","ווייל","ווײַל"}
STRONG_PUNCT = ":;.!?׃؛—"
LOWER_PUNCT = ",–"
PUNCT = ",:;.!?״\"׳'()[]–—-"
FONTDIR = Path(__file__).resolve().parent.parent / "assets"
MIN_MS = 850

@dataclass(frozen=True)
class Cue:
    num: int
    start: int
    end: int
    text: str

def ms(h,m,s,v):
    return int(v)+1000*(int(s)+60*(int(m)+60*int(h)))

def stamp(v):
    secs,t=divmod(v,1000); mins,s=divmod(secs,60); h,m=divmod(mins,60)
    return f"{h:02d}:{m:02d}:{s:02d},{t:03d}"

def read_srt(path):
    text=Path(path).read_text(encoding="utf-8-sig").strip()
    if not text:
        raise ValueError(f"{path}: empty SRT")
    out=[]; seen=set()
    for block in re.split(r"\n[ \t]*\n",text):
        lines=block.splitlines()
        if len(lines)<3 or not lines[0].strip().isdigit() or not (m:=HEADER.fullmatch(lines[1].strip())):
            raise ValueError(f"{path}: invalid SRT block {len(out)+1}")
        num=int(lines[0]); start=ms(*m.groups()[:4]); end=ms(*m.groups()[4:]); content="\n".join(lines[2:])
        if num in seen or end<=start or not content.strip() or (out and start<out[-1].start):
            raise ValueError(f"{path}: invalid ordered cue {num}")
        seen.add(num); out.append(Cue(num,start,end,content))
    return out

def write_srt(cues):
    return "\n\n".join(f"{r.num}\n{stamp(r.start)} --> {stamp(r.end)}\n{normalize_lyric_text(r.text)}" for r in cues)+"\n"

def canon(s):
    # NFKC and punctuation agnostic for matching existing timestamp anchors only.
    text=norm(s).casefold().replace("’","'")
    return "".join(c for c in text if c.isalnum())

def words(s):
    return tuple(s.split())

def manual_boundaries(s):
    out=set(); n=0
    for line in s.splitlines()[:-1]:
        n+=len(line.split())
        out.add(n)
    return out

class Measure:
    def __init__(self,fontdir=FONTDIR,width=None,style=None):
        self.typography=CaptionTypography(fontdir,style=style)
        limit=self.typography.max_width
        self.width=limit if width is None else width
        if not 0<self.width<=limit:
            raise ValueError(f"caption width must be between 1 and {limit}px")

    @lru_cache(maxsize=16384)
    def px(self,s,is_target=False):
        return self.typography.measure(s,"hebrew" if is_target else "source")

def estimate_weights(ws):
    """Approximate phrasing weights; never claim an audio-derived timing."""
    def weight(w):
        p=canon(w)
        if direction(w)=="ltr":
            return max(1,len(re.findall(r"[aeiouy]+",p))) + (0.25 if len(p)>=7 else 0)
        return max(1,0.27*len(p))
    out=[0.0]
    for w in ws:out.append(out[-1]+weight(w))
    return out

def find_prior_anchors(row,raw):
    """Only propagate local raw anchors with matching adjacent source tokens."""
    left=words(row.text)
    if not raw or len(left)<2:return {}
    span=[c for c in raw if c.end>row.start-80 and c.start<row.end+80]
    raw_words=[]; raw_start={}
    for c in span:
        w=words(c.text)
        if not w:continue
        raw_start[len(raw_words)]=c.start
        raw_words.extend(w)
    matcher=SequenceMatcher(None,[canon(w) for w in left],[canon(w) for w in raw_words],autojunk=False)
    mapping={i+k:j+k for i,j,n in matcher.get_matching_blocks() for k in range(n)}
    out={}
    for i in range(1,len(left)):
        j=mapping.get(i)
        if j in raw_start and mapping.get(i-1)==j-1 and canon(left[i]) and canon(left[i-1]):
            t=raw_start[j]
            if row.start+180<=t<=row.end-180:
                out[i]=(t,"prior_source_cue")
    return out

def parse_reviewed(path):
    """Optional {cue_number: {source_words_before_split: absolute_time_in_ms}}."""
    if not path:return {}
    data=json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(data,dict):raise ValueError("reviewed anchor JSON must be an object")
    try:
        return {int(cue):{int(i):(int(t),"reviewed") for i,t in items.items()}
                for cue,items in data.items()}
    except (AttributeError,TypeError,ValueError) as exc:
        raise ValueError("reviewed anchor JSON needs {cue: {source_word_index: time_ms}}") from exc

def parse_pairs(path):
    """Optional {cue_number: [[source_words_before_split, hebrew_words_before_split]]}."""
    if not path:return {}
    data=json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(data,dict):raise ValueError("reviewed phrase-pair JSON must be an object")
    try:
        return {int(cue):tuple((int(i),int(j)) for i,j in pairs) for cue,pairs in data.items()}
    except (TypeError,ValueError) as exc:
        raise ValueError("phrase pairs must contain integer [source, hebrew] indexes") from exc

def use_reviewed_pairs(src,tgt,metric,cuts):
    s,h=words(src.text),words(tgt.text)
    if not cuts:
        raise ValueError(f"cue {src.num}: empty reviewed phrase pair list")
    prior=(0,0); parts=[]
    for k,l in (*cuts,(len(s),len(h))):
        i,j=prior
        if not (i<k<=len(s) and j<l<=len(h)):
            raise ValueError(f"cue {src.num}: phrase pairs must be strictly increasing and internal")
        x,y=" ".join(s[i:k])," ".join(h[j:l]); a,b=metric.px(x),metric.px(y,True)
        if a>metric.width or b>metric.width:
            raise ValueError(f"cue {src.num}: reviewed phrase pair still too wide ({a}/{b}px vs {metric.width}px)")
        parts.append((k,l,x,y,a,b)); prior=(k,l)
    return s,tuple(parts)

def candidates(ws,metric,is_target):
    by=[]
    for i in range(len(ws)):
        valid=[]
        for j in range(i+1,len(ws)+1):
            t=" ".join(ws[i:j]); px=metric.px(t,is_target)
            if px<=metric.width:valid.append((j,px,t))
        by.append(valid)
    return by

def boundary_penalty(ws,k,manual,source_anchors):
    if k==len(ws):return 0.0
    left,right=ws[k-1],ws[k]; a=left.lower().replace("’","'").strip(PUNCT)
    b=right.lower().replace("’","'").strip(PUNCT)
    value=0.0
    if a in NO_END:value+=2.6
    if b in CONNECT:value-=0.5
    if left.endswith(tuple(STRONG_PUNCT)):value-=2
    if left.endswith(tuple(LOWER_PUNCT)):value-=1
    if k in manual:value-=0.6
    if k in source_anchors:value-=3.5
    return value

def choose_split(src,tgt,metric,anchors):
    s,h=words(src.text),words(tgt.text)
    if not s or not h:raise ValueError(f"cue {src.num}: empty track after parsing")
    pos=candidates(s,metric,False); poh=candidates(h,metric,True)
    sw,hw=estimate_weights(s),estimate_weights(h)
    src_breaks,he_breaks=manual_boundaries(src.text),manual_boundaries(tgt.text)
    total=src.end-src.start
    @lru_cache(maxsize=None)
    def solve(i,j):
        if i==len(s) or j==len(h):return (0,0.0,()) if (i,j)==(len(s),len(h)) else None
        best=None
        for k,spx,a in pos[i]:
            for l,hpx,b in poh[j]:
                tail=solve(k,l)
                if tail is None:continue
                n,prev,rows=tail
                target_fraction=hw[l]/hw[-1]
                source_fraction=sw[k]/sw[-1]
                # Relative paragraph progress is only a fallback semantic hint.
                metric_cost=6.5*abs(source_fraction-target_fraction)
                shape_cost=boundary_penalty(s,k,src_breaks,anchors)+boundary_penalty(h,l,he_breaks,{})
                if k<len(s):
                    if k-i==1:shape_cost+=0.7
                    if l-j==1:shape_cost+=0.7
                dwell=max(0.001,total/1000*(sw[k]-sw[i])/sw[-1])
                pace=max(0, len(b)/dwell-17)*0.07+max(0,(len(a)+len(b))/dwell-25)*0.04
                item=(n+1,prev+metric_cost+shape_cost+pace,((k,l,a,b,spx,hpx),)+rows)
                if best is None or item[:2]<best[:2]:best=item
        return best
    result=solve(0,0)
    if not result:raise ValueError(f"cue {src.num}: cannot fit both tracks at {metric.width}px without a reviewed edit")
    return s,result[2]

class AudioEnvelope:
    """Band-limited amplitude evidence for approximate boundaries, never forced alignment."""
    step_ms=10

    def __init__(self, path=None, *, values=None):
        if values is not None:
            self.db=tuple(values)
            return
        try:
            proc=subprocess.run(["ffmpeg","-v","error","-nostdin","-i",str(path),"-vn",
                "-af","highpass=f=180,lowpass=f=3800","-ar","8000","-ac","1","-f","s16le","pipe:1"],
                check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        except subprocess.CalledProcessError as exc:
            raise ValueError(f"could not decode audio {path}: {exc.stderr.decode(errors='replace')}") from exc
        samples=array("h"); samples.frombytes(proc.stdout)
        if sys.byteorder!="little":samples.byteswap()
        hop=80
        self.db=tuple(10*math.log10(max(1,sum(v*v for v in samples[i:i+hop])/hop)/32768**2)
                      for i in range(0,len(samples)-hop+1,hop))
        if not self.db:
            raise ValueError(f"decoded audio is empty: {path}")

    def pick(self, estimate, lo, hi, radius=340):
        """Prefer moderate nearby changes, not isolated transients or broad unrelated silence."""
        dt=self.step_ms
        first=max(14,(max(lo,estimate-radius)+dt-1)//dt)
        last=min(len(self.db)-15,min(hi,estimate+radius)//dt)
        if first>last:return None
        db=self.db; best=None
        for i in range(first,last+1):
            before=median(db[i-12:i-3]); mid=median(db[i-2:i+3]); after=median(db[i+3:i+12])
            delta=i*dt-estimate
            penalty=abs(delta)/120
            # For a sustained valley, the boundary should sit in the dip.
            depth=min(before,after)-mid
            if depth>=3.5 and mid<-15:
                row=(min(depth,12)-penalty,depth,delta,i*dt,"acoustic_gap_estimate")
                if best is None or row[0]>best[0]:best=row
            # A quiet lead-in and sustained gain place the boundary at a rising edge.
            rise=after-before
            near_rise=median(db[i+1:i+4])-median(db[i-4:i-1])
            if rise>=5 and near_rise>=1.5 and mid<=before+0.65*rise and before<-16 and after>=-43:
                row=(min(rise,12)+0.4*min(near_rise,8)-penalty-1,rise,delta,i*dt,"acoustic_onset_estimate")
                if best is None or row[0]>best[0]:best=row
        if not best:return None
        _,db_change,delta,at,basis=best
        return at,basis,{"acoustic_shift_ms":delta,"acoustic_evidence_db":round(db_change,1)}

def timings(src,src_words,parts,anchors,audio=None):
    enough=(src.end-src.start)>=MIN_MS*len(parts)
    per=MIN_MS if enough else max(1,(src.end-src.start)//len(parts)//2)
    if per*len(parts)>src.end-src.start:
        raise ValueError(f"cue {src.num}: insufficient millisecond duration")
    weights=estimate_weights(src_words)
    fixed={0:(src.start,"original"), len(parts):(src.end,"original")}
    for row_i,(k,*_) in enumerate(parts[:-1],1):
        if k in anchors and anchors[k][1]=="reviewed":
            fixed[row_i]=anchors[k]
    ordered=sorted(fixed)
    for left,right in zip(ordered,ordered[1:]):
        available=fixed[right][0]-fixed[left][0]
        if available<right-left:
            raise ValueError(f"cue {src.num}: reviewed timing anchors are outside or out of sequence")
        # A reviewed cut may force a short hold. Honor the cut and report pacing.
        per=min(per,available//(right-left))
    for row_i,(k,*_) in enumerate(parts[:-1],1):
        if k not in anchors or row_i in fixed:continue
        at,why=anchors[k]
        l=max(x for x in fixed if x<row_i)
        r=min(x for x in fixed if x>row_i)
        if at-fixed[l][0]>=per*(row_i-l) and fixed[r][0]-at>=per*(r-row_i):
            fixed[row_i]=(at,why)
    made=dict(fixed)
    for i in range(1,len(parts)):
        if i in fixed:continue
        l=max(x for x in fixed if x<i); r=min(x for x in fixed if x>i)
        wl=weights[parts[l-1][0]] if l else 0.0
        wr=weights[parts[r-1][0]]
        at=round(fixed[l][0]+(fixed[r][0]-fixed[l][0])*(weights[parts[i-1][0]]-wl)/(wr-wl))
        at=max(made[i-1][0]+per,min(at,fixed[r][0]-per*(r-i)))
        made[i]=(at,"estimated_phrase")
    evidence={}
    if audio:
        reading_min=[max(1200,math.ceil(1000*len(h)/17),math.ceil(1000*(len(s)+len(h))/25))
                     for _,_,s,h,_,_ in parts]
        for i in range(1,len(parts)):
            estimate,why=made[i]
            if why!="estimated_phrase":continue
            left,right=made[i-1][0],made[i+1][0]
            left_min=min(estimate-left,max(per,reading_min[i-1]))
            right_min=min(right-estimate,max(per,reading_min[i]))
            refined=audio.pick(estimate,left+left_min,right-right_min)
            if refined:
                at,basis,detail=refined
                made[i]=(at,basis)
                evidence[i]=detail
    return [made[i] for i in range(len(parts)+1)],evidence

def use_patch(src,tgt,raw,reviewed,metric,phrase_pairs=None,strict_pairs=False,audio=None):
    if [(c.num,c.start,c.end) for c in src]!=[(c.num,c.start,c.end) for c in tgt]:
        raise ValueError("SRT tracks must have identical ordered cue IDs and original intervals")
    phrase_pairs=phrase_pairs or {}
    valid={c.num for c in src}
    if unknown:=(set(phrase_pairs)|set(reviewed))-valid:
        raise ValueError(f"review JSON refers to unknown original cue(s): {sorted(unknown)}")
    sout=[];tout=[];qa=[]
    for a,b in zip(src,tgt):
        left,right=" ".join(words(a.text))," ".join(words(b.text))
        evidence={}; boundary_type="unsplit"
        if a.num in phrase_pairs:
            anchors=find_prior_anchors(a,raw)|reviewed.get(a.num,{})
            ws,parts=use_reviewed_pairs(a,b,metric,phrase_pairs[a.num])
            marks,evidence=timings(a,ws,parts,anchors,audio)
            boundary_type="reviewed_pair"
        elif metric.px(left)<=metric.width and metric.px(right,True)<=metric.width:
            parts=((len(words(left)),len(words(right)),left,right,metric.px(left),metric.px(right,True)),)
            marks=[(a.start,"original"),(a.end,"original")]
        else:
            if strict_pairs:
                raise ValueError(f"cue {a.num}: overflow requires reviewed phrase pair")
            anchors=find_prior_anchors(a,raw)|reviewed.get(a.num,{})
            ws,parts=choose_split(a,b,metric,anchors)
            marks,evidence=timings(a,ws,parts,anchors,audio)
            boundary_type="automatic_pair"
        left_out=[];right_out=[]
        for k,((source_end,hebrew_end,s,h,spx,hpx),(start,why),(end,end_why)) in enumerate(zip(parts,marks,marks[1:]),1):
            nid=len(sout)+1
            row_a=Cue(nid,start,end,s);row_b=Cue(nid,start,end,h)
            sout.append(row_a);tout.append(row_b);left_out.append(s);right_out.append(h)
            secs=(end-start)/1000
            flags=(["short"] if secs<1.2 else ["long"] if secs>7 else [])
            if len(h)/secs>17:flags.append("hebrew_cps")
            if (len(s)+len(h))/secs>25:flags.append("combined_cps")
            if len(parts)>1 or flags:
                qa.append({"parent":a.num,"id":nid,"part":k,"parts":len(parts),"start_ms":start,"end_ms":end,
                           "start_basis":why,"end_basis":end_why,"source_px":spx,"hebrew_px":hpx,
                           "pair_basis":boundary_type,"source_words_through":source_end,"hebrew_words_through":hebrew_end,
                           **evidence.get(k-1,{}),
                           "hebrew_cps":round(len(h)/secs,1),"combined_cps":round((len(s)+len(h))/secs,1),"flags":flags})
        assert " ".join(left_out)==left and " ".join(right_out)==right
    summary={"original_cues":len(src),"output_cues":len(sout),"split_parents":len({x["parent"] for x in qa if x["parts"]>1}),
       "prior_source_boundaries":sum(x["start_basis"]=="prior_source_cue" for x in qa),
       "reviewed_boundaries":sum(x["start_basis"]=="reviewed" for x in qa),
       "estimated_boundaries":sum(x["start_basis"]=="estimated_phrase" for x in qa),
       "acoustic_estimated_boundaries":sum(x["start_basis"].startswith("acoustic_") for x in qa),
       "reviewed_pair_parents":len({x["parent"] for x in qa if x["pair_basis"]=="reviewed_pair"}),
       "unreviewed_phrase_pairs":sorted({x["parent"] for x in qa if x["pair_basis"]=="automatic_pair"}),
       "flagged_reading_cues":sum(bool(x["flags"]) for x in qa),
       "max_source_px":max(metric.px(c.text) for c in sout),"max_hebrew_px":max(metric.px(c.text,True) for c in tout)}
    return sout,tout,{"summary":summary,"review":qa}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--hebrew",type=Path,required=True)
    p.add_argument("--raw-source",type=Path,help="Existing raw SRT; only matching neighboring source cue starts can serve as timing references")
    p.add_argument("--reviewed-anchors",type=Path,help="Reviewed absolute times and parent cue/source split index JSON")
    p.add_argument("--phrase-pairs",type=Path,help="Reviewed parent cue and paired source/Hebrew word split indexes JSON")
    p.add_argument("--require-phrase-pairs",action="store_true",help="Refuse an overflow without reviewed phrase pairs")
    p.add_argument("--audio",type=Path,help="Local original audio or source-aligned vocals to refine estimates; no network")
    p.add_argument("--out",type=Path,required=True,help="Output directory for source.srt, hebrew.srt, and layout.json")
    p.add_argument("--font-dir",type=Path,default=FONTDIR)
    p.add_argument("--style",type=Path,help="Use the same optional style JSON passed to the renderer")
    p.add_argument("--width",type=int,help=f"Extra conservative width cap; approved default {MAX_WIDTH}px")
    arg=p.parse_args(argv)
    try:
        metric=Measure(arg.font_dir,arg.width,arg.style)
        src,tgt,report=use_patch(read_srt(arg.source),read_srt(arg.hebrew),read_srt(arg.raw_source) if arg.raw_source else [],
                                 parse_reviewed(arg.reviewed_anchors),metric,parse_pairs(arg.phrase_pairs),
                                 arg.require_phrase_pairs,AudioEnvelope(arg.audio) if arg.audio else None)
        arg.out.mkdir(parents=True,exist_ok=True)
        for k,txt in (("source.srt",write_srt(src)),("hebrew.srt",write_srt(tgt)),
                      ("layout.json",json.dumps(report,ensure_ascii=False,indent=2)+"\n")):
            (arg.out/k).write_text(txt,encoding="utf-8")
        print(json.dumps(report["summary"],ensure_ascii=False))
        return 0
    except (ValueError,OSError) as exc:
        print(exc,file=sys.stderr)
        return 2

if __name__=="__main__":
    sys.exit(main())
