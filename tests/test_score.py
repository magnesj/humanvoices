"""Reading a score, without rendering: python -m pytest tests/test_score.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "engine"))
import sing


def note(start, end, midi, text="", syllabic="single", tied=False, bar=1):
    return dict(start=start, end=end, midi=midi, text=text, syllabic=syllabic, tied=tied, bar=bar)


def test_a_divided_part_keeps_the_top_note_and_the_words():
    notes, bars = sing.one_line([note(0, 480, 60, "la"), note(0, 480, 64),
                                 note(480, 960, 62, tied=False)])
    assert [(n["midi"], n["text"]) for n in notes] == [(64, "la"), (62, "")]
    assert bars == [1]


def test_ties_are_joined_past_a_lower_note():
    notes, _ = sing.one_line([note(0, 480, 64, "la"), note(0, 480, 60),
                              note(480, 960, 64, tied=True), note(480, 960, 60, tied=True)])
    assert [(n["start"], n["end"], n["midi"]) for n in notes] == [(0, 960, 64)]


def test_percussion_is_not_spelled_out():
    notes = [note(0, 240, 48, "d", "begin"), note(240, 480, 48, "g", "end")]
    assert sing.set_lyrics(notes) == []
    assert [n["lyric"] for n in notes] == ["duh", "guh"]


def test_two_parts_of_a_kind_get_their_own_names(tmp_path):
    part = ('<part id="P{0}"><measure><attributes><divisions>1</divisions></attributes>'
            '<note><pitch><step>C</step><octave>4</octave></pitch><duration>1</duration></note>'
            '</measure></part>')
    info = ('<score-part id="P{0}"><score-instrument><instrument-sound>voice.baritone'
            '</instrument-sound></score-instrument></score-part>')
    xml = tmp_path / "a.musicxml"
    xml.write_text("<score-partwise><part-list>" + info.format(1) + info.format(2) + "</part-list>"
                   + part.format(1) + part.format(2) + "</score-partwise>", encoding="utf-8")
    parts, _, _ = sing.read_score(xml)
    assert [(p["name"], p["genc"]) for p in parts] == [("baritone", 100), ("baritone-2", 100)]


def score(tmp_path, name, sound, clef):
    xml = tmp_path / "b.musicxml"
    xml.write_text(
        f'<score-partwise><part-list><score-part id="P1"><part-name>{name}</part-name>'
        f'<score-instrument><instrument-sound>{sound}</instrument-sound></score-instrument>'
        '</score-part></part-list><part id="P1"><measure><attributes><divisions>1</divisions>'
        f'<clef><sign>{clef}</sign></clef></attributes><note><pitch><step>C</step><octave>4</octave>'
        '</pitch><duration>1</duration></note></measure></part></score-partwise>', encoding="utf-8")
    return sing.read_score(xml)[0]


def test_the_part_name_tells_the_voice_when_the_instrument_does_not(tmp_path):
    assert [p["name"] for p in score(tmp_path, "Alt", "keyboard.piano", "G")] == ["alto"]
    assert [p["name"] for p in score(tmp_path, "A", "voice.soprano", "G")] == ["alto"]
    assert score(tmp_path, "Piano", "keyboard.piano", "G") == []


def test_only_a_tenor_in_treble_clef_sounds_an_octave_lower(tmp_path):
    assert score(tmp_path, "Tenor", "voice.tenor", "G")[0]["notes"][0]["midi"] == 48
    assert score(tmp_path, "Tenor", "voice.tenor", "F")[0]["notes"][0]["midi"] == 60
