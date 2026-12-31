# Example: If Ye Love Me

*If Ye Love Me* by Thomas Tallis, adapted by S. O. S. (2004) and typeset by Stan Sanderson.

Source: the [Mutopia Project](https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=412)
(Mutopia-2014/08/05-412), original file
[tallis-love-a4.pdf](https://www.mutopiaproject.org/ftp/TallisT/tallis-love/tallis-love-a4.pdf).
The typesetter placed it in the public domain.

| File | What it is |
|---|---|
| `tallis-if-ye-love-me.pdf` | The source PDF, with the piano reduction on page 2 removed |
| `tallis-if-ye-love-me.mscz` | Made from that PDF with `pdf2mscz` from [pdf2musescore](https://github.com/magnesj/pdf2musescore), then corrected: "He may" is two words, and the tempo of 70 from the source is added |
| `1-soprano.mp3` to `4-bass.mp3` | Rehearsal tracks made from the score, each with that voice in front |

Vocal: CHiAKi (DiffSinger). [Terms of the voice](https://chiaki.ch/en/character/chiaki#chiaki-terms).

To make the tracks again, from the repository root:

```powershell
python engine\sing.py examples\tallis\tallis-if-ye-love-me.mscz output\tallis
```
