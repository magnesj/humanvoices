"""Compare sung and written pitch for every longer note: python tests/check_song.py OUTDIR"""
import json, sys, wave
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "engine"))
import sing

work = Path(sys.argv[1]).resolve() / "work"
parts, tempos, fermatas = sing.read_score(work / "score.musicxml")
tempos = sing.tempo_map(tempos, fermatas)
shifts = work / "shifts.json"      # voices sung away from the written octave
shifts = json.loads(shifts.read_text(encoding="utf-8")) if shifts.exists() else {}

def f0(x, rate):
    lo, hi, n = int(rate / 1100), int(rate / 60), len(x) - int(rate / 60)
    a = x[:n]
    s = np.array([np.dot(a, x[l:l+n]) / (np.linalg.norm(a) * np.linalg.norm(x[l:l+n]) + 1e-9)
                  for l in range(lo, hi)])
    if s.max() < 0.6: return None
    for i in range(1, len(s) - 1):
        if s[i] > 0.9 * s.max() and s[i] >= s[i-1] and s[i] >= s[i+1]:
            return rate / (lo + i)

for p in [q for q in parts if q["name"] == sys.argv[2]] if len(sys.argv) > 2 else parts:
    with wave.open(str(work / f"{p['name']}.wav")) as w:
        rate = w.getframerate() // 2
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float)[::2]
    total, bad = 0, []
    for n in p["notes"]:
        a, b = (sing.seconds(t + sing.LEAD_IN, tempos) for t in (n["start"], n["end"]))
        if b - a < 0.4: continue
        errs = []
        for k in (0.45, 0.6, 0.75):
            i = int((a + (b - a) * k) * rate)
            v = f0(x[i:i + int(0.08 * rate)], rate) if i + rate // 10 < len(x) else None
            if v: errs.append(69 + 12 * np.log2(v / 440) - n["midi"] - shifts.get(p["name"], 0))
        if not errs: continue
        total += 1
        e = float(np.median(errs))
        if abs(e) > 0.6: bad.append((n["bar"], n["midi"], round(e, 1)))
    print(f"{p['name']}: {len(bad)} of {total} long notes off by more than 0.6 semitone", bad[:25])
