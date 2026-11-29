## The beat

Under almost all music runs a steady pulse, the **beat**: what you tap your foot to. How fast it goes is the
**tempo**, counted in **beats per minute** (BPM). At 60 BPM there is one beat a second; at 120, two.

:::math From BPM to seconds
- One beat lasts 60 / BPM seconds. At 72 BPM: 60 / 72 = {{decimal 60:72 | digits=3}} s.
- Halves and quarters of a beat follow: at 120 BPM a beat is 0.5 s, an eighth note 0.25 s, a sixteenth 0.125 s.
- Doubling the BPM halves every length. That's why a beat tracker that counts eighth notes as beats reports twice
  the tempo you feel (more at the end of this chapter).
:::

## Meter and time signatures

Beats fall into groups, with the first beat of each group a little stronger. The group is a **bar** (or measure),
and the pattern of strong and weak beats is the **meter**. Each bar below starts with a louder note; listen for
how the groups of four and of three feel different:

{{rhythm q q q q / q q q q | bpm=100}}

{{rhythm q q q / q q q / q q q | time=3/4 | bpm=120}}

A **time signature** at the start of the music states the meter with two numbers. The top says how many beats
are in a bar; the bottom says which note value counts as one beat (4 = a quarter note, 8 = an eighth note).

| Time signature | Beats per bar | Feel | Typical of |
|---|---|---|---|
| 4/4 | four quarters | strong – weak – medium – weak | most pop, rock and ballads |
| 3/4 | three quarters | strong – weak – weak | waltzes, some ballads |
| 2/4 | two quarters | strong – weak | marches, polkas |
| 6/8 | two groups of three eighths | strong – weak – weak, medium – weak – weak | lilting ballads, jigs |
| 12/8 | four groups of three eighths | a slow four with triplets inside | slow blues, soul |

**6/8 is not 3/4.** Both hold six eighth notes, but 3/4 groups them in three pairs (1 & 2 & 3 &) while 6/8 groups
them in two threes (**1** 2 3 **4** 5 6). 6/8 is felt in two big beats, each divided into three: a **compound**
meter. 2/4, 3/4 and 4/4, whose beats divide into two, are **simple** meters.

{{rhythm e e e e e e / e e e e e e | time=6/8 | bpm=150}}

pianoviz decides between three and four beats a bar. A song in 6/8 is neither, so it gets whichever fits its
tracked beats better; read its bars with that in mind.

## Strong and weak beats

In 4/4 the first beat is the strongest (the **downbeat**), the third the next strongest, and the second and fourth
weak. Classical music and melodies lean on 1 and 3. Pop, rock, soul and jazz turn this round with a **backbeat**:
the drums hit hardest on 2 and 4, and clapping along on 2 and 4 is what makes a song swing or groove.

Many tunes don't start on the downbeat but just before it, on a **pickup** (or upbeat): "Happy **Birth**-day" has
two pickup notes before the first strong syllable.

## Tempo words

Classical scores name the tempo in Italian. The BPM ranges are rough; books and metronomes differ:

| Word | Meaning | Roughly |
|---|---|---|
| Largo | broad | 40–60 BPM |
| Adagio | at ease, slow | 66–76 |
| Andante | walking | 76–108 |
| Moderato | moderate | 108–120 |
| Allegro | lively, fast | 120–156 |
| Presto | very fast | 168–200 |

Changes of tempo have names too: **ritardando** (rit.) slows down, **accelerando** (accel.) speeds up, **a tempo**
returns to the tempo, and **rubato** means bending the time freely, stretching one moment and catching up after.
Solo piano covers use a lot of rubato, which is why their beats are harder to track than a band's.

## Your songs' tempos

pianoviz measures each song's tempo from its beats. A beat tracker can lock onto twice or half the beat you feel,
so a slow ballad may show at 140 BPM when you count 70; trust your foot.

{{songs tempo}}

Practise any tempo with the [metronome](/app/learn.html#metronome): Space starts it, T taps the tempo.
