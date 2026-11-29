## Notes between the keys

Twelve equal steps to the octave is one choice among many. Instruments without fixed pitches, the voice, the
violin, the oud, the ney, a fretless bass, can play anywhere between the piano's keys, and many musical traditions
use those in-between notes on purpose.

The simplest in-between note is the **quarter tone**, half a half step: 50 cents. Here is A4 and the quarter tone
above it, 440 · 2^(1/24) = {{hz A4 | times=1.0293}} Hz. Played together they beat about 13 times a second, a
sound no two piano keys can make:

{{wave 440 452.89 | ms=500}}

## Maqam and makam

The classical music of the Arab world, Turkey, Iran and their neighbours is built on **modes** (maqam in Arabic,
makam in Turkish, dastgah in Persian). A maqam is more than a scale: it has its own typical phrases, notes to rest
on, and a path through the range (the *seyir* in Turkish music). Its steps are not only halves and wholes.

- **Arabic music** writes its in-between notes with **quarter tones**, a grid of 24 steps to the octave. The grid
  is a notation: in practice each maqam, and each region, places those notes a little differently.
- **Maqam Rast** on C runs C, D, E half-flat, F, G, A, B half-flat, C: its E and B lie about a quarter tone lower
  than the piano's E and B. The third is neither major nor minor.
- **Maqam Hijaz** on D runs D E♭ F♯ G A B♭ C D. Its step from E♭ to F♯ is the augmented second of harmonic minor
  (chapter 7), and it needs no quarter tones: a piano can play it.
- **Turkish makam theory** (the Arel–Ezgi–Uzdilek system) divides the whole tone into **nine commas**, or the octave
  into 53. Its intervals are counted in commas: a whole tone is 9, and the smaller steps are 8, 5, 4 or 1. In
  Turkish Rast on G, the third and the seventh sit a comma below the piano's B and F♯.

:::math Why 53
- One comma of 53 to the octave is 1200 / 53 = {{decimal 1200:53 | digits=2}} cents. It is close to both commas of
  chapter 4, the Pythagorean ({{cents 531441:524288}} cents) and the syntonic ({{cents 81:80}} cents).
- A fifth of 31 commas is 31 · 1200 / 53 = {{decimal 37200:53 | digits=2}} cents, against the pure fifth's
  {{cents 3:2}}: almost exact. Twelve-step tuning gives 700.
- A major third of 17 commas is {{decimal 20400:53 | digits=2}} cents, against the pure {{cents 5:4}}: far closer than
  the piano's 400.
- So 53 equal steps come very close to the pure intervals of Part I, which is why theorists, from ancient China
  to the 17th century, kept finding it.
:::

## Other tunings around the world

- **India:** classical theory names 22 **shrutis** in an octave, fine positions from which a raga's notes are
  chosen. A singer places them by ear, and the same note may be tuned differently in two ragas.
- **Indonesia:** a Javanese or Balinese **gamelan** uses two tunings: **slendro**, five notes in nearly equal
  steps, and **pelog**, seven unequal ones. Each gamelan is tuned as a set, in its own way, so two gamelans rarely
  match exactly.
- **Thailand:** classical music is often described as seven nearly equal steps to the octave, about 171 cents each.
- **The West:** composers have tried quarter-tone pianos, and tunings of 19, 31 or more steps to the octave.

## What a twelve-key instrument does with them

A piano can only pick the nearest keys. Hijaz and other maqams without quarter tones fit well. Rast does not: its
half-flat E falls between E♭ and E, and pianists playing such music choose one, or decorate the note to suggest
the space between. Some keyboards and synthesizers can be retuned, which is how in-between notes reach a
keyboard at all.

For pianoviz, a note a quarter tone away from the keys lies right on the border between two of them (50 cents
each way). A transcription of such music would likely choose one neighbour or the other, or switch between them,
so the notes it shows would only approximate what was played.
