"""Sing a MuseScore score: one MP3 per voice, that voice in front of the others.

usage: python engine/sing.py SCORE.mscz OUTDIR [--check] [--exact] [--background N] [--tenor-up]

The voice shapes the pitch itself, which sounds lively but gets a few notes wrong. Bass and
baritone parts are sung at exactly the written pitch, because that shaping fails on low notes.
--exact does the same for every voice.
"""
import argparse, copy, json, re, subprocess, sys, wave
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "tools/ou/current"
CLI = APP / "OpenUtau.Cli.exe"
SINGER = APP / "Singers/Chiaki"
PHONEMIZER = "OpenUtau.Core.DiffSinger.DiffSingerARPAPlusEnglishPhonemizer"
MUSESCORE = Path(r"C:\Program Files\MuseScore 4\bin\MuseScore4.exe")
TPQ = 480                # ticks per quarter note
LEAD_IN = 4 * TPQ        # silence before bar 1
BACKGROUND = 0.3         # level of the other voices
LOW_VOICES = ("bass", "baritone")    # always sung at the written pitch
# Per voice, by MusicXML instrument sound: (gender curve, octave shift)
VOICES = {"voice.tenor": (42, -1), "voice.baritone": (100, 0), "voice.bass": (100, 0)}
SPELLING = {"dm": "dm[d ah m]", "dt": "dt[d ah t]", "hoo": "who", "ba": "ba[b aa]",
            "d": "duh", "g": "guh"}
PERCUSSION = {"d", "g"}  # sung as written apart, even when the score joins them: "d-g"
DYNAMICS = {"pp": 0.4, "p": 0.55, "mp": 0.7, "mf": 0.85, "f": 1.0, "ff": 1.15}
STEP = dict(C=0, D=2, E=4, F=5, G=7, A=9, B=11)
# Part names that name a voice. They count for more than the instrument, which is wrong or
# missing after a staff has been split or a score has been set to play on piano.
PART_NAMES = {"solo": ("solo", "solist"), "soprano": ("s", "sop", "sopr", "sopran", "soprano"), "alto": ("a", "alt", "alto"),
              "tenor": ("t", "ten", "tenor"), "baritone": ("bar", "bari", "baritone", "baryton"),
              "bass": ("b", "bas", "bass")}


def playback_order(measures):
    """Bar indices as played, and which time each bar is heard.

    Follows repeats, endings, D.C., D.S., "to coda" and "fine". After a D.C. or D.S. the repeats
    are not taken again, and only the last ending is played.
    """
    forward, backward, endings = set(), {}, {}
    marks = {key: {} for key in ("segno", "coda", "dalsegno", "dacapo", "tocoda", "fine")}
    for ms in measures.values():
        open_ending = None
        for i, m in enumerate(ms):
            for sound in m.iter("sound"):
                for key, found in marks.items():
                    if sound.get(key):
                        found[i] = sound.get(key)
            for b in m.findall("barline"):
                r, e = b.find("repeat"), b.find("ending")
                if r is not None and r.get("direction") == "forward":
                    forward.add(i)
                elif r is not None:
                    backward[i] = int(r.get("times") or 2)
                if e is not None and e.get("type") == "start":
                    open_ending = {int(x) for x in re.findall(r"\d+", e.get("number"))}
                if open_ending:
                    endings[i] = open_ending
                if e is not None and e.get("type") != "start":
                    open_ending = None
    count = max(map(len, measures.values()))
    final = {}                          # per ending bar: the last ending of its group
    for i in range(count):
        if i in endings and i not in final:
            group = [i]
            while group[-1] + 1 in endings:
                group.append(group[-1] + 1)
            final.update(dict.fromkeys(group, max(max(endings[k]) for k in group)))
    segno = {name: i for i, name in marks["segno"].items()}
    coda = {name: i for i, name in marks["coda"].items()}
    order, i, start, time, done = [], 0, 0, 1, set()
    repeated, jumped = None, False      # the latest repeat bar taken; whether D.C./D.S. is done
    while i < count:
        if not jumped:
            if i in forward and i != start:
                start, time = i, 1
            elif repeated is not None and i > repeated and i not in endings:
                start, time, repeated = i, 1, None      # past a finished repeat
        if i in endings and (final[i] if jumped else time) not in endings[i]:
            i += 1
            continue
        order.append((i, time))
        if jumped and i in marks["fine"]:
            break
        if jumped and marks["tocoda"].get(i) in coda:
            i = coda[marks["tocoda"][i]]
            continue
        if not jumped and i in backward and i not in done:
            if time < backward[i]:
                repeated, i, time = i, start, time + 1
                continue
            done.add(i)
        if not jumped and (i in marks["dacapo"] or marks["dalsegno"].get(i) in segno):
            i = 0 if i in marks["dacapo"] else segno[marks["dalsegno"][i]]
            jumped, time = True, 2                      # the second verse, if there is one
            continue
        i += 1
    return order


def one_line(notes):
    """One singer sings one note at a time: keep the top note wherever a part divides.

    Returns the notes in time order and the bars where something was left out.
    """
    line, dropped = [], set()
    for n in sorted(notes, key=lambda n: (n["start"], -n["midi"])):
        if line and n["start"] == line[-1]["start"]:
            dropped.add(n["bar"])
            if not line[-1]["text"] and n["text"]:      # the words may be on the lower note
                line[-1].update(text=n["text"], syllabic=n["syllabic"])
            continue
        if line and n["start"] < line[-1]["end"]:
            dropped.add(line[-1]["bar"])
            line[-1]["end"] = n["start"]
        line.append(n)
    joined = []
    for n in line:
        last = joined[-1] if joined else None
        if n["tied"] and last and last["midi"] == n["midi"] and last["end"] == n["start"]:
            last["end"] = n["end"]
        else:
            joined.append(n)
    return joined, sorted(dropped)


def voice_kind(name, sound):
    """Which voice a part is, or None for an instrument."""
    words = re.findall(r"[a-z]+", name.lower())
    for kind, names in PART_NAMES.items():
        if len(words) == 1 and words[0] in names:
            return kind
    return sound[6:] if sound.startswith("voice.") else None


def read_score(path):
    """Return (parts, tempos, fermatas). Times are in ticks from bar 1."""
    root = ET.parse(path).getroot()
    measures = {p.get("id"): p.findall("measure") for p in root.findall("part")}
    walked, lengths, plain_treble = {}, [], set()
    for pid, ms in measures.items():
        divisions, items, clefs = 1, [], {}
        for i, m in enumerate(ms):
            pos = end = last = 0
            for el in m:
                if el.tag == "attributes" and el.findtext("divisions"):
                    divisions = int(el.findtext("divisions"))
                dur = int(el.findtext("duration") or 0) * TPQ // divisions
                for clef in el.findall("clef"):
                    clefs[clef.get("number", "1")] = (clef.findtext("sign") == "G"
                                                      and clef.find("clef-octave-change") is None)
                if el.tag == "note" and clefs.get(el.findtext("staff") or "1"):
                    plain_treble.add(el)
                if el.tag == "backup":
                    pos -= dur
                elif el.tag == "forward":
                    pos += dur
                elif el.tag == "note":
                    if el.find("grace") is not None:
                        continue
                    if el.find("chord") is not None:
                        items.append((i, last, el, dur))
                        continue
                    items.append((i, pos, el, dur))
                    last, pos = pos, pos + dur
                else:
                    items.append((i, pos, el, 0))
                end = max(end, pos)
            if i == len(lengths):
                lengths.append(end)
            else:
                lengths[i] = max(lengths[i], end)
        walked[pid] = items
    order = playback_order(measures)
    starts = np.concatenate([[0], np.cumsum([lengths[i] for i, _ in order])]).astype(int).tolist()

    parts, tempos, fermatas = [], {}, {}
    for info in root.findall("part-list/score-part"):
        pid = info.get("id")
        sound = info.findtext(".//instrument-sound") or ""
        kind = voice_kind(info.findtext("part-name") or "", sound)
        genc, octave = VOICES.get(f"voice.{kind}", (0, 0))
        notes, marks, wedges = [], [], []
        bars = {}
        for i, pos, el, dur in walked[pid]:
            bars.setdefault(i, []).append((pos, el, dur))
        played = [(starts[k] + pos, i, time, el, dur)
                  for k, (i, time) in enumerate(order) for pos, el, dur in bars.get(i, [])]
        for t, i, time, el, dur in played:
            for s in el.iter("sound"):
                if s.get("tempo"):
                    tempos[t] = float(s.get("tempo"))
            for d in el.iter("dynamics"):
                if len(d) and d[0].tag in DYNAMICS:
                    marks.append((t, DYNAMICS[d[0].tag]))
            for w in el.iter("wedge"):
                wedges.append((t, w.get("type")))
            if el.tag != "note" or el.find("pitch") is None:
                continue
            if el.find(".//fermata") is not None:
                fermatas[t] = max(dur, fermatas.get(t, 0))
            midi = (12 * (int(el.findtext("pitch/octave")) + 1) + STEP[el.findtext("pitch/step")]
                    + int(float(el.findtext("pitch/alter") or 0)))
            if el in plain_treble:      # a tenor written an octave above where it sounds
                midi += 12 * octave
            tied = any(x.get("type") == "stop" for x in el.findall("tie"))
            verses = el.findall("lyric")
            lyric = next((x for x in verses if x.get("number") == str(time)),
                         verses[0] if verses else None)
            text = "".join(x.text or "" for x in lyric.findall("text")) if lyric is not None else ""
            notes.append(dict(start=t, end=t + dur, midi=midi, text=text,
                              syllabic=lyric.findtext("syllabic") if lyric is not None else None,
                              bar=i + 1, tied=tied))
        if kind:
            notes, divided = one_line(notes)
            if not notes:
                continue
            # Two parts of the same kind must not share file names.
            name, same = kind, sum(p["kind"] == kind for p in parts)
            if same:
                name = f"{name}-{same + 1}"
            parts.append(dict(name=name, kind=kind, genc=genc, notes=notes, marks=marks,
                              wedges=wedges, divided=divided))
    return parts, dict(sorted(tempos.items())), fermatas


def set_lyrics(notes):
    """Give each note the lyric OpenUtau expects. Returns bars that had to be guessed."""
    def clean(s):
        return re.sub(r"[^A-Za-z']", "", s).lower()

    guessed, i, previous_end = [], 0, None
    while i < len(notes):
        n = notes[i]
        if not n["text"]:
            if previous_end == n["start"]:
                n["lyric"] = "+~"                      # melisma
            else:
                n["lyric"] = "ooh"
                guessed.append(n["bar"])
        elif n["syllabic"] in ("begin", "middle"):
            word, syllables, j = [n["text"]], [], i + 1
            while j < len(notes):
                m = notes[j]
                if m["text"]:
                    word.append(m["text"])
                    syllables.append(j)
                    if m["syllabic"] not in ("middle",):
                        break
                j += 1
            n["lyric"] = clean("".join(word))
            last = syllables[-1] if syllables else i
            if all(clean(w) in PERCUSSION for w in word):
                for k in [i, *syllables]:
                    notes[k]["lyric"] = SPELLING[clean(notes[k]["text"])]
                for k in range(i + 1, last):
                    if k not in syllables:
                        notes[k]["lyric"] = "+~"
                i, previous_end = last + 1, notes[last]["end"]
                continue
            for k in range(i + 1, last + 1):
                notes[k]["lyric"] = "+" if k in syllables else "+~"
            i, previous_end = last + 1, notes[last]["end"]
            continue
        else:
            word = clean(n["text"])
            n["lyric"] = SPELLING.get(word, word) or "ooh"
        previous_end, i = n["end"], i + 1
    return guessed


def run(*args):
    r = subprocess.run([str(CLI), *map(str, args), "--prefs", "default"],
                       capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise SystemExit(r.stderr[-3000:])
    return json.loads(r.stdout)


def tempo_map(tempos, fermatas):
    """Tempo changes, with fermata notes held half as long again."""
    def at(t):
        return next((b for p, b in reversed(list(tempos.items())) if p <= t),
                    next(iter(tempos.values()), 120))
    out = dict(tempos)
    out.setdefault(0, at(0))
    for t, dur in fermatas.items():
        out[t] = at(t) / 1.5
        out.setdefault(t + dur, at(t + dur))
    return sorted(out.items())


def write_ustx(part, tempos, template, path):
    project = copy.deepcopy(template)
    project["bpm"] = tempos[0][1]
    project["tempos"] = [dict(position=0 if t == 0 else t + LEAD_IN, bpm=b) for t, b in tempos]
    voice = project["voice_parts"][0]
    model = voice["notes"][0]
    voice["position"] = 0
    voice["notes"] = []
    for n in part["notes"]:
        note = copy.deepcopy(model)
        note.update(position=n["start"] + LEAD_IN, duration=n["end"] - n["start"],
                    tone=n["midi"], lyric=n["lyric"])
        voice["notes"].append(note)
    voice["duration"] = part["notes"][-1]["end"] + 2 * LEAD_IN
    path.write_text(yaml.safe_dump(project, sort_keys=False, allow_unicode=True), encoding="utf-8")


def make_template(out):
    score = dict(bpm=100, singer=str(SINGER), phonemizer=PHONEMIZER, notes=[["la", "C4", "1/4"]])
    (out / "template.json").write_text(json.dumps(score), encoding="utf-8")
    run("ustx", out / "template.json", "--out", out / "template.ustx")
    return yaml.safe_load((out / "template.ustx").read_text(encoding="utf-8-sig"))


def seconds(tick, tempos):
    total, last, bpm = 0.0, 0, tempos[0][1]
    for t, b in tempos[1:]:
        t += LEAD_IN
        if t >= tick:
            break
        total += (t - last) / TPQ * 60 / bpm
        last, bpm = t, b
    return total + (tick - last) / TPQ * 60 / bpm


def envelope(part, tempos, length, rate):
    """Gain over time from dynamic marks and hairpins."""
    marks = sorted(part["marks"]) or [(0, DYNAMICS["mf"])]
    hairpins = [w[0] for w in sorted(part["wedges"])]
    points = [(0.0, marks[0][1])]
    level = marks[0][1]
    for t, value in marks[1:]:
        start = max((h for h in hairpins if t - 8 * TPQ <= h < t), default=t - TPQ // 4)
        points += [(seconds(start + LEAD_IN, tempos), level), (seconds(t + LEAD_IN, tempos), value)]
        level = value
    x, y = zip(*points)
    return np.interp(np.arange(length) / rate, x, y).astype(np.float32)


def mix(parts, tempos, stems, rate, out, background=BACKGROUND):
    length = max(map(len, stems))
    voices = []
    for part, s in zip(parts, stems):
        s = np.pad(s, (0, length - len(s)))
        active = s[np.abs(s) > 0.01]
        s = s * (0.1 / np.sqrt(np.mean(active ** 2)))  # level the voices
        voices.append(s * envelope(part, tempos, length, rate))
    for lead, part in enumerate(parts):
        total = sum(v * (1.0 if i == lead else background) for i, v in enumerate(voices))
        total *= min(1.0, 0.95 / np.abs(total).max())
        name = f"{lead + 1}-{part['name']}"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "f32le", "-ar", str(rate),
                        "-ac", "1", "-i", "-", "-b:a", "160k", str(out / f"{name}.mp3")],
                       input=total.astype("<f4").tobytes(), check=True)
        print(f"{name}.mp3  {length / rate:.0f} s")


def main(score, out, check=False, exact=False, background=BACKGROUND, tenor_up=False):
    out = Path(out).resolve()
    work = out / "work"
    work.mkdir(parents=True, exist_ok=True)
    xml = work / "score.musicxml"
    subprocess.run([str(MUSESCORE), "-o", str(xml), str(Path(score).resolve())],
                   check=True, capture_output=True)
    parts, tempos, fermatas = read_score(xml)
    tempos = tempo_map(tempos, fermatas)
    template = make_template(work)
    shifts = {p["name"]: 12 for p in parts if tenor_up and p["kind"] == "tenor"}
    (work / "shifts.json").write_text(json.dumps(shifts), encoding="utf-8")  # for check_song.py
    stems, rate = [], 44100
    for part in parts:
        name = part["name"]
        for n in part["notes"]:
            n["midi"] += shifts.get(name, 0)
        guessed = set_lyrics(part["notes"])
        ustx = work / f"{name}.ustx"
        write_ustx(part, tempos, template, ustx)
        print(f"{name}: {len(part['notes'])} notes, guessed lyrics in bars {sorted(set(guessed))}")
        if part["divided"]:
            print(f"  ! only the top note is sung in bars {part['divided']}. "
                  "If two parts share this staff, split it first.")
        if check:
            res = run("phonemize", ustx, "--singer", SINGER, "--allow-errors")
            (work / f"{name}.phonemes.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
            continue
        wav = work / f"{name}.wav"
        written = exact or part["kind"] in LOW_VOICES
        run("render", ustx, "--singer", SINGER, "--out", wav,
            "--load-pitch", "none" if written else "untuned",
            "--steps", 20, "--steps-variance", 40, "--steps-pitch", 10, "--seed", 1,
            "--curve", f"genc={part['genc']}")
        made = wav if wav.exists() else next(work.glob(f"{name}*.wav"))
        with wave.open(str(made)) as w:
            rate = w.getframerate()
            stems.append(np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768)
    if not check:
        mix(parts, tempos, stems, rate, out, background)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description="One sung rehearsal track per voice.")
    args.add_argument("score")
    args.add_argument("out")
    args.add_argument("--check", action="store_true", help="read and check, without rendering")
    args.add_argument("--exact", action="store_true", help="every voice at the written pitch")
    args.add_argument("--background", type=float, default=BACKGROUND,
                      help="level of the other voices (default %(default)s)")
    args.add_argument("--tenor-up", action="store_true", help="sing the tenor an octave up")
    main(**vars(args.parse_args()))
