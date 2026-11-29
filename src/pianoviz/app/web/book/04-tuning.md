## The problem

Chapter 3 found the smoothest intervals in simple ratios: the octave 2:1, the fifth 3:2, the major third 5:4.
A keyboard has a fixed set of keys, tuned once. So can twelve keys per octave be tuned so that every octave,
every fifth and every major third is pure? No. And the reason is plain arithmetic: powers of 3 and 5 never
land exactly on powers of 2.

## Stacking pure fifths

Start on C and go up by pure fifths, twelve times: C G D A E B F♯ C♯ G♯ D♯ A♯ E♯ B♯. On the keyboard B♯ is
C again, seven octaves up. If the fifths are pure, the last note should be exactly 2^(7) = 128 times the first.
It isn't:

(3/2)^(12) = 531441 / 4096 = {{decimal 531441:4096 | digits=2}}

Twelve pure fifths overshoot seven octaves by a ratio of {{decimal 531441:524288}}, about a quarter of a half
step. This gap is the **Pythagorean comma**.

:::math The Pythagorean comma
- Twelve fifths: (3/2)^(12) = 3^(12) / 2^(12) = 531441 / 4096.
- Seven octaves: 2^(7) = 128 = 524288 / 4096.
- The gap: 531441 / 524288 = {{decimal 531441:524288 | digits=5}}, which is {{cents 531441:524288}} cents.
- The same in cents, more simply: 12 · {{cents 3:2 | digits=3}} − 7 · 1200 = {{cents 531441:524288}}.
:::

So a circle of pure fifths can't close. Every tuning system in this chapter is a different answer to the
question: **where do we hide the comma?**

## Pythagorean tuning: all the fifths but one

The oldest answer, used in medieval Europe: tune eleven pure fifths and let the twelfth take the whole comma.
That last fifth, usually G♯ to E♭, is {{cents 531441:524288}} cents too narrow and sounds so rough it was
called the **wolf**. Music simply avoided it.

The thirds are the bigger problem. Four fifths up from C, minus two octaves, gives E: (3/2)^(4) / 4 = 81/64,
which is {{cents 81:64}} cents. The pure major third, 5:4, is {{cents 5:4}}. The Pythagorean third is wider by
the ratio 81:80, {{cents 81:80}} cents, another gap with its own name: the **syntonic comma**. Medieval music
treated thirds as dissonances, and with this tuning that's what they were.

## Just intonation: pure, but only in one key

The opposite answer: tune each note of the scale by small ratios to the home note, so the main chords are pure.
In C major: C 1/1, D 9/8, E 5/4, F 4/3, G 3/2, A 5/3, B 15/8. Then C–E–G is exactly 4:5:6, and so are F–A–C and
G–B–D. These chords ring with no beating at all.

But the notes only serve that one key. Take D to A, which should be a fifth: (5/3) / (9/8) = 40/27, only
{{cents 40:27}} cents, a fifth that is a syntonic comma ({{cents 81:80}} cents) too narrow. A D minor chord
in this tuning sounds out of tune, and moving to another key makes it worse. Singers and string players can do
something like just intonation, nudging each note as the harmony moves. A keyboard can't.

## Meantone and well temperament

Between the two, Renaissance keyboard players found **quarter-comma meantone** (16th century): make every fifth
narrow by a quarter of the syntonic comma, about 5.4 cents. Four such fifths then give a pure 5:4 major third.
In the common keys it sounds sweet, with eight pure major thirds; but the comma still has to go somewhere, and a
wolf fifth (now too wide, about 738 cents) makes keys with many sharps or flats unusable.

From the late 17th century, **well temperaments** (by Werckmeister, Kirnberger and others) spread the comma
unevenly over several fifths. Every key became usable, but each kept its own colour: keys near C calm and
nearly pure, keys with many sharps or flats sharper-edged. J. S. Bach's **Well-Tempered Clavier** (Book I, 1722)
has a prelude and fugue in all 24 major and minor keys, showing that one tuning could serve them all. Whether
he had a well temperament or equal temperament in mind is still debated.

## Equal temperament

The modern answer: share the comma out evenly. Each of the twelve fifths gives up a twelfth of it,
{{cents 531441:524288}} / 12 ≈ 1.96 cents, so every fifth is exactly 700 cents and the circle closes. All half
steps are equal: 2^(1/12), as in chapter 2. It became the standard tuning for pianos during the 19th century.

What it gives: **every key is the same.** You can move a song to any key, or change key in the middle, and
nothing goes out of tune. That's why pianoviz's Key button can shift a whole song up or down freely.

What it costs: no interval except the octave is pure.

| Interval | Pure ratio | Pure (cents) | Equal (cents) | Equal minus pure |
|---|---|---|---|---|
| Fifth | 3:2 | {{cents 3:2}} | 700 | {{tempered 3:2 7}} |
| Fourth | 4:3 | {{cents 4:3}} | 500 | {{tempered 4:3 5}} |
| Major third | 5:4 | {{cents 5:4}} | 400 | {{tempered 5:4 4}} |
| Minor third | 6:5 | {{cents 6:5}} | 300 | {{tempered 6:5 3}} |
| Major sixth | 5:3 | {{cents 5:3}} | 900 | {{tempered 5:3 9}} |
| Minor sixth | 8:5 | {{cents 8:5}} | 800 | {{tempered 8:5 8}} |

The fifths and fourths are almost pure. The thirds and sixths are off by about a seventh of a half step, which
you can hear: a piano's major third C4–E4 beats about {{beat C4 E4 5:4}} times a second (chapter 3). Listen
to a pure major third, then the piano's, both played with a few overtones. The second has a fast shimmer:

{{wave 261.63 327.03 | ms=60 | harmonics=6 | sum | caption=A pure major third, 261.63 and 327.03 Hz (exactly 5:4), each with five overtones.}}

{{wave C4 E4 | ms=60 | harmonics=6 | sum | caption=The piano's major third, C4 and E4 (400 cents). It looks almost the same: listen for the shimmer.}}

The shimmer comes from two overtones that nearly meet: C4's 5th harmonic, {{hz C4 | times=5}} Hz, and E4's 4th,
{{hz E4 | times=4}} Hz. In a pure third they would be the same frequency. Here they are about ten hertz apart,
so they beat ten times a second:

{{wave 1308.13 1318.51 | ms=500 | caption=C4's 5th harmonic and E4's 4th together: half a second, five beats.}}

We hear piano thirds as normal because they are what we grew up with.

:::math Equal minus pure, worked out
- The equal major third: 4 half steps = 400 cents. The pure one: 1200 · log_(2)(5/4) = {{cents 5:4}} cents.
- 400 − {{cents 5:4}} = {{tempered 5:4 4}} cents: the piano's third is wider.
- The equal minor third: 300 − {{cents 6:5}} = {{tempered 6:5 3}} cents: narrower.
- In frequency: E4 on the piano is {{hz E4}} Hz; a pure third above C4 would be {{hz C4}} · 5/4 = {{hz C4 | times=1.25}} Hz.
:::

## The real piano

Real piano strings are stiff steel, not the ideal strings of chapter 3. Stiffness makes their overtones a
little **sharper** than exact whole multiples (this is called inharmonicity), and more so the shorter and
thicker the string: at the top and the bottom of the keyboard.

So a tuner doesn't set octaves to exactly 2:1. They match each octave to the strings' real overtones, which
pushes the high notes slightly sharp and the low notes slightly flat: **stretched tuning**. At the far ends of
the keyboard the stretch reaches a few tens of cents, more on small pianos with short strings. A piano tuned
exactly to the formula would sound flat in the treble.

For pianoviz, all of this stays inside one key's width: each key covers 100 cents, 50 on either side. A piano
stretched a little, or a recording tuned to A = 442 Hz ({{cents 442:440 | digits=1}} cents up), should still
give the same keys.
