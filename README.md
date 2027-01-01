# humanvoices

Makes choir rehearsal tracks from a MuseScore 4 score: one MP3 per voice, singing the lyrics, with
that voice in front and the others quieter behind it. Everything is rendered on your own PC.

If the song is only a PDF, [pdf2musescore](https://github.com/magnesj/pdf2musescore) can turn it into
a MuseScore score first.

## Setup (Windows)

Needs MuseScore 4, Python 3.13 and ffmpeg (on the PATH).

1. `pip install -r requirements.txt`
2. Download `OpenUtau-Chiaki-win-x64-Portable.zip` from
   [OpenUtau-Chiaki 1.4.0](https://github.com/chiakich/OpenUtau-chiaki/releases/tag/v1.4.0)
   (about 620 MB) and unzip it to `tools\ou\`, so that `tools\ou\current\OpenUtau.Cli.exe` exists.
   Expected SHA-256: `e8599a54a44076b5ed879c0a8c410739bd8d69477363a2ffa3d5bb3c3a791c03`

## Use

```powershell
python engine\sing.py "path\to\song.mscz" output\song-name
```

| Option | Effect |
|---|---|
| `--check` | read the score and check pronunciation without rendering |
| `--exact` | every voice at exactly the written pitch: flatter, but with fewer wrong notes |
| `--background N` | level of the other voices, 0.3 by default; lower puts the lead voice further in front |
| `--tenor-up` | sing the tenor an octave up |

A four-minute song with five voices takes about 13 minutes on an RTX 3070.

By default the voice shapes the pitch itself, except for bass and baritone parts, which are sung
as written.
Listen through before sharing: a few notes can come out wrong.

`python tests\check_song.py output\song-name` compares the sung pitch with the score.

## Example

[`examples/tallis`](examples/tallis) has a public domain score and the four tracks made from it.

## Limits

- English lyrics only.
- Repeats, endings, D.C., D.S., codas and "fine" are followed. A "tacet first time" note is not:
  every voice sings each time.
- Percussion parts and grace notes are left out.
- A tenor part in a plain treble clef is sung an octave lower than written.
- The part name ("Alt", "Tenor", "B") says which voice a part is; without such a name, the instrument does.
- MuseScore's Play button does not sing. A plugin cannot act as an instrument that receives lyrics,
  so the voices are rendered to audio files and played outside MuseScore.
- There is no MuseScore plugin yet; run the script from a terminal.
- Split shared soprano/alto or tenor/bass staves into one staff per voice first. Where a part
  divides, only the top note is sung, and the bars are listed.

## The voice

All parts are sung by CHiAKi, one female voice; the male sound comes from its gender setting. The
recommended range is C3-G5, and G#2-B2 is usable. Bass lines that go lower may sound off pitch.

The renderer, [OpenUtau-Chiaki](https://github.com/chiakich/OpenUtau-chiaki), is a young project
with few users.

## Credit

Credit the voice when you share the tracks: "Vocal: CHiAKi (DiffSinger)".
[Terms of the voice](https://chiaki.ch/en/character/chiaki#chiaki-terms).
