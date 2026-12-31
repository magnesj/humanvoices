"""Render a four-part test phrase and make one mix per voice."""
import json, math, subprocess, wave, array
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "tools/ou/current"
CLI = APP / "OpenUtau.Cli.exe"
OUT = ROOT / "output/test"
LYRICS = ["sing", "to", "the", "morning", "+", "the", "light", "is", "new"]
BEATS = ["1/4", "1/4", "1/4", "1/4", "1/2", "1/4", "1/4", "1/2", "1/1"]
PARTS = {  # pitches, gender curve (GENC, above 0 sounds male)
    "S": ("G4 A4 B4 C5 B4 A4 G4 A4 G4", 0),
    "A": ("E4 F4 G4 G4 G4 F4 E4 F4 E4", 0),
    "T": ("C4 C4 D4 E4 D4 C4 C4 C4 C4", 42),
    "B": ("C3 F3 G3 C3 G2 F3 C3 G2 C3", 100),
}

def run(*args):
    r = subprocess.run([str(CLI), *map(str, args), "--prefs", "default"],
                       capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise SystemExit(r.stderr[-2000:])
    return json.loads(r.stdout)

stems = {}
for name, (pitches, genc) in PARTS.items():
    score = {"bpm": 80, "singer": str(APP / "Singers/Chiaki"),
             "phonemizer": "OpenUtau.Core.DiffSinger.DiffSingerARPAPlusEnglishPhonemizer",
             "notes": [list(n) for n in zip(LYRICS, pitches.split(), BEATS)]}
    src, ustx, wav = OUT / f"{name}.json", OUT / f"{name}.ustx", OUT / f"dry_{name}.wav"
    src.write_text(json.dumps(score), encoding="utf-8")
    run("ustx", src, "--out", ustx)
    res = run("render", ustx, "--singer", APP / "Singers/Chiaki", "--out", wav,
              "--load-pitch", "untuned", "--steps", 20, "--steps-variance", 40,
              "--steps-pitch", 10, "--seed", 1, "--curve", f"genc={genc}")
    if res.get("warnings"):
        print(name, "warnings:", res["warnings"])
    made = wav if wav.exists() else sorted(OUT.glob(f"dry_{name}*.wav"))[0]
    with wave.open(str(made)) as w:
        rate = w.getframerate()
        assert w.getnchannels() == 1 and w.getsampwidth() == 2
        stems[name] = array.array("h", w.readframes(w.getnframes()))

length = max(map(len, stems.values()))
rms = {n: math.sqrt(sum(x * x for x in s) / len(s)) for n, s in stems.items()}
gain = {n: 3000 / rms[n] for n in stems}  # level the four voices
for lead in stems:
    mix = [0.0] * length
    for n, s in stems.items():
        g = gain[n] * (1.0 if n == lead else 0.3)
        for i, x in enumerate(s):
            mix[i] += g * x
    scale = min(1.0, 32000 / max(map(abs, mix)))
    with wave.open(str(OUT / f"lead_{lead}.wav"), "wb") as w:
        w.setparams((1, 2, rate, 0, "NONE", ""))
        w.writeframes(array.array("h", (int(v * scale) for v in mix)).tobytes())
    print(f"lead_{lead}.wav  {length / rate:.1f} s")
