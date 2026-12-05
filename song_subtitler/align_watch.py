#!/usr/bin/env python3
"""Align separately timed original and translated SRTs without trusting cue IDs."""
from __future__ import annotations
import argparse, json, re
from dataclasses import dataclass
from pathlib import Path
from math import inf
from statistics import median

TIME=r"(\d{2,}):(\d{2}):(\d{2})[,.](\d{3})"
RANGE=re.compile(rf"^\s*{TIME}\s*-->\s*{TIME}(?:\s.*)?$")
@dataclass(frozen=True)
class Cue:
    start:int
    end:int
    text:str

def millis(parts):
    h,m,s,ms=map(int,parts)
    if m>59 or s>59: raise ValueError(f"Invalid SRT timestamp: {parts}")
    return ((h*60+m)*60+s)*1000+ms

def read(path:Path)->list[Cue]:
    raw=path.read_text(encoding="utf-8-sig")
    out=[]
    for block in re.split(r"\n[ \t]*\n",raw.strip()):
        rows=block.splitlines()
        if len(rows)<2:continue
        pos=next((i for i,l in enumerate(rows[:2]) if RANGE.match(l)),None)
        if pos is None: raise ValueError(f"Invalid SRT cue in {path.name}")
        match=RANGE.match(rows[pos]); a,b=millis(match.groups()[:4]),millis(match.groups()[4:])
        words=" ".join(" ".join(rows[pos+1:]).split()).strip()
        if words and b>a:out.append(Cue(a,b,words))
    if not out: raise ValueError(f"No usable cues in {path.name}")
    return sorted(out,key=lambda item:(item.start,item.end))

def fmt(ms):
    h,v=divmod(ms,3600000);m,v=divmod(v,60000);s,v=divmod(v,1000)
    return f"{h:02}:{m:02}:{s:02},{v:03}"
def write(path,cues):
    path.write_text("\n\n".join(f"{i}\n{fmt(c.start)} --> {fmt(c.end)}\n{c.text}" for i,c in enumerate(cues,1))+"\n",encoding="utf-8")
def union(c):
    return min(x.start for x in c),max(x.end for x in c)
def align(a,b,duration):
    n,m=len(a),len(b)
    scores=[[inf]*(m+1) for _ in range(n+1)]
    prev={}
    scores[0][0]=0
    def relax(i,j,u,v,score,kind):
        new=scores[i][j]+score
        if new<scores[u][v]-1e-10:
            scores[u][v]=new; prev[u,v]=(i,j,kind)
    for i in range(n+1):
        for j in range(m+1):
            if scores[i][j]==inf:continue
            if i<n:relax(i,j,i+1,j,1.05,'missing_translation')
            if j<m:relax(i,j,i,j+1,1.00,'extra_translation')
            for k in range(1,min(3,n-i)+1):
                aa=a[i:i+k]; ast,ae=union(aa)
                for l in range(1,min(3,m-j)+1):
                    bb=b[j:j+l];bst,be=union(bb)
                    h=max(0,min(ae,be)-max(ast,bst)); u=max(ae,be)-min(ast,bst)
                    if h==0 or (ast>be or bst>ae):continue
                    if any(y.start-x.end>1400 for grp in (aa,bb) for x,y in zip(grp,grp[1:])):continue
                    longest=max(ae-ast,be-bst)
                    if longest>11500 and (k+l>2):continue
                    penalty=1.28*(1-h/u)+0.29*(k+l-2)+min(0.65,abs(ast-bst)/5000+abs(ae-be)/6500)
                    relax(i,j,i+k,j+l,penalty,'pair')
    i,j=n,m; steps=[]
    while i or j:
        s,t,action=prev[i,j];steps.append((a[s:i],b[t:j],action));i,j=s,t
    sx=[]; tx=[]; logs=[]; paired=0; mismatches=0; offsets=[]
    for aa,bb,action in reversed(steps):
        if action!='pair':
            part=aa or bb; logs.append({"kind":action,"start_ms":part[0].start,"end_ms":part[-1].end});continue
        st,en=union(aa); bt,be=union(bb)
        en=min(en,duration)
        src=" ".join(c.text for c in aa); tgt=" ".join(c.text for c in bb)
        if sx and st<sx[-1].end:
            if st-sx[-1].start>=250:
                sx[-1]=Cue(sx[-1].start,st,sx[-1].text);tx[-1]=Cue(tx[-1].start,st,tx[-1].text)
            else:
                st=sx[-1].end
        if en-st<250:
            logs.append({"kind":"short_after_clip","start_ms":st,"end_ms":en});continue
        off=max(abs(st-bt),abs(en-be)); offsets.append(off)
        if off>1800 or len(src)>115 or len(tgt)>115 or en-st>9500:
            logs.append({"kind":"manual_review","start_ms":st,"end_ms":en,"boundary_delta_ms":off,"source_chars":len(src),"target_chars":len(tgt)})
            mismatches+=1
        sx.append(Cue(st,en,src));tx.append(Cue(st,en,tgt));paired+=len(aa)
    report={"input_source_cues":n,"input_translation_cues":m,"original_cues_retained":paired,"aligned_cues":len(sx),"median_max_boundary_delta_ms":int(median(offsets)) if offsets else None,"flags":logs,"manual_review_count":mismatches}
    return sx,tx,report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,required=True);p.add_argument('--target',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--duration',type=float,required=True)
    opt=p.parse_args()
    if opt.duration<=0:raise ValueError("Invalid media duration")
    opt.out.mkdir(parents=True,exist_ok=True)
    a,b,report=align(read(opt.source),read(opt.target),round(opt.duration*1000))
    (opt.out/'alignment.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    if not a:raise ValueError("No matching cues")
    write(opt.out/'source.srt',a);write(opt.out/'hebrew.srt',b)
    print(json.dumps({k:v for k,v in report.items() if k!='flags'}))
if __name__=='__main__':main()
