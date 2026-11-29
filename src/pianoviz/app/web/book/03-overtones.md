## A string vibrates in many ways at once

A string held at both ends can swing as a whole, in one big arc. It can also swing in two halves, with a still
point in the middle; in three thirds; in four quarters; and so on. A half-length piece swings twice as fast as
the whole, a third three times as fast. When the hammer strikes, the string does all of these at once, each a
little weaker than the one before. So one piano note is really a whole family of frequencies:

f, 2f, 3f, 4f, 5f, …

The lowest, f, is the **fundamental** and gives the note its name. The others are its **overtones** (also called
harmonics or partials), and the whole family is the **harmonic series**. Your ear fuses them into a single
note, and their mix of strengths is the note's tone colour (chapter 1). A hard strike makes the higher ones
stronger, which is why loud piano notes sound brighter.

## The harmonic series on the keyboard

Here are the first sixteen harmonics of C2, the C two octaves below middle C, each placed on the nearest key:

{{overtones C2 16}}

Press **One by one** to hear the series climb as pure tones, then **All together**: the sixteen tones fuse into
something close to a single low C with a reedy colour. **The nearest keys** plays them on the piano's keys.

Read the table from the top:

- Harmonics **1, 2, 4, 8 and 16** are all C: each doubling is an octave (chapter 2).
- **3** is G3, an octave and a fifth up, and **6** is G4: the fifth is the first new note the series makes.
- **5** is E4, and **10** is E5: the major third arrives next.
- **7** is a B♭ that is too low: 1200 · log_(2)(7/4) = {{cents 7:4}} cents above C4, where the piano's B♭4 is
  at 1,000. **11** and **13** fall almost halfway between two keys. These are notes equal temperament simply
  doesn't have.
- The higher you go, the closer the harmonics crowd. From the 8th to the 16th the steps shrink from a whole
  tone to about a half step: the series is a scale that keeps getting finer.

## Consonance: simple ratios

Two notes sound smooth together, **consonant**, when their frequencies are in a simple ratio. Rough-sounding
pairs, **dissonant** ones, have complicated ratios. Here are the intervals of the octave with the whole-number
ratio each stands for in **just intonation** (tuning by such ratios; chapter 4), next to the piano's equal half
steps:

| Interval | Half steps | Ratio | Pure (cents) | Piano (cents) |
|---|---|---|---|---|
| Octave | 12 | 2:1 | {{cents 2:1}} | 1,200 |
| Fifth | 7 | 3:2 | {{cents 3:2}} | 700 |
| Fourth | 5 | 4:3 | {{cents 4:3}} | 500 |
| Major sixth | 9 | 5:3 | {{cents 5:3}} | 900 |
| Major third | 4 | 5:4 | {{cents 5:4}} | 400 |
| Minor third | 3 | 6:5 | {{cents 6:5}} | 300 |
| Minor sixth | 8 | 8:5 | {{cents 8:5}} | 800 |
| Minor seventh | 10 | 9:5 | {{cents 9:5}} | 1,000 |
| Major second | 2 | 9:8 | {{cents 9:8}} | 200 |
| Major seventh | 11 | 15:8 | {{cents 15:8}} | 1,100 |
| Half step | 1 | 16:15 | {{cents 16:15}} | 100 |
| Tritone | 6 | 45:32 | {{cents 45:32}} | 600 |

Going down the table the ratios need bigger numbers, and the intervals sound less settled. Why should simple
numbers sound smooth? Because then the two notes **share overtones**. Take a fifth, C and the G above it (3:2).
G's 2nd harmonic and C's 3rd harmonic are the same frequency; so are G's 4th and C's 6th, G's 6th and C's 9th.
Half of G's overtones are already in C's. For a half step (16:15) the first shared overtone is C's 16th
harmonic, high up where it is faint, and many overtones below it nearly meet without meeting. Those near-misses
are what we hear as roughness.

:::math Which overtones two notes share
- Lower note f, upper note (p/q) · f, with p:q in lowest terms (fifth: p = 3, q = 2).
- The upper note's k-th harmonic is k · (p/q) · f. It is a harmonic of the lower note exactly when q divides k.
- So every q-th harmonic of the upper note coincides with every p-th harmonic of the lower, the first one at
  p · f. The smaller p and q, the more shared overtones, and the lower (stronger) they sit.
- Octave: they meet at 2f. Fifth: at 3f. Fourth: at 4f. Major third: at 5f. Half step: at 16f.
:::

You can see it in the sound wave. Two pure tones a fifth apart, 200 and 300 Hz, add up to a shape that repeats
every 10 ms, a hundred times a second. A half step, 200 and 213.33 Hz, makes a pattern that takes 75 ms to come
round again:

{{wave 200 300 | ms=30}}

{{wave 200 213.33 | ms=30}}

This explanation, by beating between overtones, comes from Hermann von Helmholtz (1863). It explains much
of what we hear, though how consonant something sounds also depends on what music you grew up with.

## Beating

Two notes very close in frequency, say 440 and 444 Hz, don't sound like two notes. You hear one note that swells
and fades **four times a second**. The two waves drift in and out of step: in step they add up, out of step
they cancel. The number of swells a second is the difference of the frequencies, |f_(1) − f_(2)|:

{{wave 440 444 | ms=1000}}

:::math Where the beats come from
- Add two waves: sin(2π f_(1) t) + sin(2π f_(2) t) = 2 · cos(π (f_(1) − f_(2)) t) · sin(π (f_(1) + f_(2)) t).
- The sine is a tone at the average frequency, 442 Hz. The cosine is a slow swell that multiplies it.
- The swell is loudest at each peak and trough of the cosine, twice per cycle, so you hear
  2 · (f_(1) − f_(2)) / 2 = |f_(1) − f_(2)| = 4 beats a second.
:::

Slow beats sound like a wobble. Once they pass about 15 to 20 a second you stop hearing a wobble and hear a
rough, buzzing tone instead: that roughness is the dissonance of the last section, made by overtones that are
close but not equal.

Piano tuners listen for exactly this. Each note's two or three strings are turned until their beating stops.
Intervals are set by the beats between overtones: in a piano fifth from A3 to E4, A3's 3rd harmonic and E4's
2nd harmonic beat about {{beat A3 E4 3:2}} times a second; in a major third from C4 to E4, C4's 5th and E4's 4th
harmonics beat about {{beat C4 E4 5:4}} times a second. A tuner counts these to place every key.

## Why the major chord sounds settled

Look again at the harmonics of C2: numbers **4, 5 and 6** are C4, E4 and G4, a C major chord. A major triad's
three notes are in the ratio 4:5:6, three neighbours in one harmonic series. Play the first six harmonics of C2
on the keys and you hear a wide C major chord:

{{keys C2 C3 G3 C4 E4 G4 | together | labels=1,2,3,4,5,6}}

So a major chord is, in a sense, already inside a single low note. The ear hears its notes as belonging to one
root. A minor triad, like A C E, is 10:12:15: its notes meet in a series whose root lies far below all of them,
so they hold together less firmly. This is one reason major sounds bright and stable, and chapter 11 builds on
it. Minor's darker colour (chapter 7) is partly this, and partly habit.

{{chord C}}
