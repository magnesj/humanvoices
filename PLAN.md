# Local singing voices for MuseScore: plan

## Goal
Press one button in MuseScore and get audio of each vocal part singing its lyrics at the written pitches, rendered entirely on this PC.

## Limit to accept first
A MuseScore plugin cannot act as an instrument that receives lyrics, and MuseScore 4 plugins reportedly cannot play audio. A VST instrument does not help, because it gets notes without lyrics.
So the voices are **rendered to audio files and played outside MuseScore**. Pressing Play in MuseScore will not sing.

## Architecture
    MuseScore plugin (QML button)
      -> local engine (Python)
           1. .mscz -> MusicXML       (MuseScore command line)
           2. MusicXML -> note list   (pitch, timing, syllable, dynamics per part)
           3. note list -> .ustx      (OpenUtau project file)
           4. render with DiffSinger on the RTX 3070
           5. mix -> one WAV/MP3 per part, plus a full choir mix

The engine works on its own from the command line. The plugin is only a front end.

## Steps
Each step ends with a check. Do not start the next one until it passes.

### 0. Feasibility tests
- Note the MuseScore version (Help > About).
- Render one hand-made four-bar phrase from the command line. Candidate: the OpenUtau-Chiaki fork, which ships `OpenUtau.Cli`.
- Test lyrics in the language you actually sing.
- Read the voicebank's terms of use.
- Test whether a minimal QML plugin can start an external program (QProcess).

**Check:** the phrase is understandable and sounds acceptable to you. If it does not, stop here and use Cantai or Cantamus.

### 1. Score reader
- Convert with the MuseScore command line, then parse the MusicXML.
- Handle ties, slurs/melismas, hyphenated syllables, rests, tempo changes, repeats and voltas, multiple verses, transposing clefs (tenor).
- Shared S/A or T/B staves: split them first with the existing `musescore-split-voices` skill.

**Check:** automated tests on small scores, comparing note count, onset times and syllables.

### 2. Project writer and renderer
- Write one track per part to `.ustx` and call the renderer.
- Cache per part, so only changed parts are rendered again.

**Check:** a full song renders, and each part starts and ends in time with MuseScore's own audio export.

### 3. Musical quality
- Map dynamics and hairpins to volume.
- Place consonants before the beat, add breaths at rests, adjust vibrato.
- Choose a voice (or pitch/timbre settings) for each of S, A, T, B.

**Check:** you listen to all four parts and the mix.

### 4. MuseScore plugin
- One command, "Sing this score": save, run the engine, show progress or errors, open the output folder.
- If step 0 shows that QProcess does not work, use a drag-and-drop script or a folder watcher instead.

**Check:** works from a clean MuseScore start on a real score.

### 5. Rehearsal tracks
- For each voice, export a mix with that part loud and the others quiet.

## Proposed layout
    engine/   read_score.py, write_ustx.py, render.py, mix.py, cli.py
    plugin/   SingScore.qml
    tests/    small scores and expected note lists
    output/   rendered audio

## Risks
| Risk | Effect | Response |
|---|---|---|
| No good voice for your language (Norwegian is unconfirmed) | Unusable pronunciation | Test in step 0; training a voicebank is a separate, much larger project |
| Renderer is a small third-party fork | May break or be abandoned | Keep it behind `render.py` so it can be replaced; review it before running |
| Voicebank terms | May restrict sharing the audio | Read them before distributing tracks |
| Solo voice models used for a choir | Thin or synthetic sound | Layer two or three slightly varied takes per part |

## Decisions
- English lyrics first. Norwegian is wanted but not required.
- One audio file per voice: that voice in front, the other three quieter behind it. The S file has A, T and B as background singers, and likewise for A, T and B.
- Tracks are used for rehearsal in a choir of 20 members.

## Step 0 status (2026-12-31)
- Renderer downloaded to tools/, checksum matched. It renders from the command line on Windows.
- Test: python tests/test_phrase.py, output in output/test/.
- Measured pitch: within 0.3 semitone of the score, except G2 in the bass (0.9 and 2 semitones sharp).
- The renderer adds a silent lead-in of about one bar.
- Still open: your listening verdict, the MuseScore version, and whether a QML plugin can start a program.

## Findings on the voice (CHiAKi 1.8.3)
- Free to use, including commercially, with credit, e.g. "Vocal: CHiAKi (DiffSinger)".
- English is one of its stronger languages. Norwegian is not in its list.
- It is one female voice. Recommended range is C3-G5; G#2-B2 is usable. A male sound comes from its gender setting.
- Bass lines often go below C3, so the bass part may need a second, male voicebank.
- The renderer (OpenUtau-Chiaki 1.4.0) is a young project with few users, about 620 MB.
- Terms: https://chiaki.ch/en/character/chiaki#chiaki-terms

## Sources
- OpenUtau-Chiaki CLI: https://github.com/chiakich/OpenUtau-chiaki/blob/master/OpenUtau.Cli/README-agents.md
- QProcess in plugins (old forum thread): https://musescore.org/en/node/348558
- Plugins and audio playback: https://github.com/Xeena2812/musescore-audio-companion
