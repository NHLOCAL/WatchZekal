#!/usr/bin/env python3
"""Compare Gemini SRT boundary timestamps against TorchAudio MMS_FA on mix and voice stem."""
import argparse
import csv
from contextlib import redirect_stdout
import math
import re
import sys
import unicodedata
from pathlib import Path
from statistics import median



def from_stamp(value: str) -> float:
    h, m, s, q = map(int, re.split("[:,.]", value))
    return h * 3600 + m * 60 + s + q / 1000


def load_cues(path: Path, first: int, last: int):
    result = []
    for group in re.split(r"\n[ \t]*\n+", path.read_text(encoding="utf-8-sig").strip()):
        i, timing, *lyrics = group.splitlines()
        i = int(i)
        if first <= i <= last:
            a, b = map(from_stamp, timing.split(" --> "))
            result.append((i, a, b, " ".join(lyrics)))
    if [r[0] for r in result] != list(range(first, last + 1)):
        raise ValueError("Selected SRT IDs are not consecutively present")
    return result


def normalized_words(lyric: str, romanizer, lang: str):
    clean = unicodedata.normalize("NFKC", lyric).translate(str.maketrans({"װ":"וו","ױ":"וי","ײ":"יי","’":"'","׳":"'"}))
    if lang != "eng":
        clean = romanizer.romanize_string(clean, lcode=lang)
    simple = "".join(c for c in unicodedata.normalize("NFKD", clean.casefold()) if not unicodedata.combining(c))
    return re.findall(r"[a-z]+(?:'[a-z]+)*", simple)


def wave(path, rate):
    import numpy as np
    from scipy.io import wavfile
    from scipy.signal import resample_poly
    import torch

    sr, wave = wavfile.read(path)
    if np.issubdtype(wave.dtype, np.integer):
        wave = wave.astype(np.float32) / float(max(abs(np.iinfo(wave.dtype).min), np.iinfo(wave.dtype).max))
    if wave.ndim == 2:
        wave = wave.mean(axis=1)
    wave = wave.astype(np.float32, copy=False)
    if rate != sr:
        common = math.gcd(rate, sr)
        wave = resample_poly(wave, rate//common, sr//common)
    return torch.from_numpy(np.ascontiguousarray(wave)).unsqueeze(0)


def emit(path, cues, cue_words, t0, bundle, model, tokenize, aligner):
    import torch

    wav = wave(path, bundle.sample_rate)
    if wav.size(1) > 40 * bundle.sample_rate:
        raise ValueError("Pilot only: audio exceeds 40 seconds")
    if t0 > cues[0][1] or t0 + wav.size(1)/bundle.sample_rate < cues[-1][2]:
        raise ValueError("Selected audio window must encompass source cue bounds")
    with torch.inference_mode():
        emission, _ = model(wav)
        groups = aligner(emission[0], tokenize([w for ws in cue_words for w in ws]))
    if len(groups) != sum(map(len, cue_words)):
        raise ValueError("Model did not return every word")
    # Same time-axis conversion as the official MMS_FA tutorial.
    step = wav.size(1) / emission.size(1) / bundle.sample_rate
    out = []
    idx = 0
    for (number, gs, ge, _), words in zip(cues,cue_words):
        chosen = [tok for word in groups[idx:idx+len(words)] for tok in word]
        idx += len(words)
        begin = t0 + chosen[0].start * step
        end = t0 + chosen[-1].end * step
        weight = sum(tok.end-tok.start for tok in chosen)
        score = sum(tok.score*(tok.end-tok.start) for tok in chosen)/weight
        out.append((number, gs, ge, begin, end, begin-gs, end-ge, score))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--srt",type=Path,required=True)
    p.add_argument("--mix",type=Path,required=True)
    p.add_argument("--stem",type=Path,help="Local vocals WAV of the identical time window, optional")
    p.add_argument("--lang",choices=("eng","yid","heb"),required=True)
    p.add_argument("--first",type=int,required=True)
    p.add_argument("--last",type=int,required=True)
    p.add_argument("--offset",type=float,required=True)
    p.add_argument("--threads",type=int,default=3)
    p.add_argument("--noncommercial", action="store_true", help="Confirm research/noncommercial use of the Meta CC BY-NC 4.0 checkpoint")
    args = p.parse_args()
    if not args.noncommercial:
        p.error("Meta MMS weights are CC BY-NC 4.0; only pass --noncommercial for eligible use")
    if args.first > args.last or not math.isfinite(args.offset) or args.offset < 0:
        p.error("Invalid cue range or excerpt offset")
    try:
        import torch
        import torchaudio
        from scipy.io import wavfile
        if args.lang != "eng":
            from uroman import Uroman
    except ImportError as e:
        p.error(f"Install the optional review dependencies in LYRIC_V2.md: {e}")
    if not hasattr(torchaudio.functional, "forced_align"):
        p.error("Install compatible TorchAudio 2.8 for MMS_FA forced alignment")
    torch.set_num_threads(args.threads)
    cues = load_cues(args.srt,args.first,args.last)
    romanizer = Uroman() if args.lang != "eng" else None
    words = [normalized_words(c[-1],romanizer,args.lang) for c in cues]
    sr, samples = wavfile.read(args.mix, mmap=False)
    if args.stem is not None:
        stem_sr, stem_samples = wavfile.read(args.stem, mmap=False)
        if abs(len(samples)/sr - len(stem_samples)/stem_sr) > .02:
            p.error("Optional vocals stem does not match the mix duration within one frame")
    duration = len(samples)/sr
    del samples
    if args.stem is not None:
        del stem_samples
    if not all(words):
        raise ValueError("At least one cue normalizes to empty")
    model_bundle = torchaudio.pipelines.MMS_FA
    with redirect_stdout(sys.stderr):
        model = model_bundle.get_model(with_star=False).eval()
    aligner = model_bundle.get_aligner()
    tokenize = model_bundle.get_tokenizer()
    output = csv.writer(sys.stdout,delimiter="\t",lineterminator="\n")
    output.writerow(("input","cue","srt_start","srt_end","mms_start","mms_end","start_delta","end_delta","token_score","review"))
    sources = [("mix",args.mix)]
    if args.stem is not None:
        sources.append(("stem",args.stem))
    for name,p in sources:
        results = emit(p,cues,words,args.offset,model_bundle,model,tokenize,aligner)
        for i,*values in results:
            flags = []
            if abs(values[4]) >= .25:
                flags.append("check_start")
            if abs(values[5]) >= .60:
                flags.append("check_end")
            if values[3] >= args.offset + duration - .04:
                flags.append("end_at_crop_edge")
            output.writerow((name,i,*[f"{a:.3f}" for a in values],",".join(flags)))
        print(f"{name}: n={len(results)}, median signed start delta={median(x[5] for x in results):+.3f}s; median absolute difference={median(abs(x[5]) for x in results):.3f}s; median token score={median(x[7] for x in results):.3f}",file=sys.stderr)


if __name__ == "__main__":
    main()
