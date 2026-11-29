## What a key is

A **key** is a home note plus a scale. "In A♭ major" means the music mostly uses the notes of the A♭ major scale
and comes to rest on A♭. The home note is the **tonic**; the tonic chord is where the music feels finished.

A key is about the whole song, not every note: melodies borrow notes from outside the scale, and songs change key
(chapter 16). But most of the time most notes belong to it.

## Key signatures

Writing a ♯ or ♭ before every F♯ in G major would be tiresome, so sheet music puts the key's sharps or flats once,
at the start of every line: the **key signature**. Each major key has its own, and its relative minor shares it.

- **Sharps** always come in the order F C G D A E B ("Father Charles Goes Down And Ends Battle").
- **Flats** come in the reverse order, B E A D G C F ("Battle Ends And Down Goes Charles' Father").
- **Reading a sharp key:** the last sharp is the 7th degree, so the tonic is a half step above it. Last sharp C♯:
  D major.
- **Reading a flat key:** the second-to-last flat is the tonic. Flats B♭ E♭ A♭: E♭ major. One flat (B♭) is F
  major, which you simply learn.

| Sharps | Major | Minor | | Flats | Major | Minor |
|---|---|---|---|---|---|---|
| 0 | C | A | | 0 | C | A |
| 1 | G | E | | 1 | F | D |
| 2 | D | B | | 2 | B♭ | G |
| 3 | A | F♯ | | 3 | E♭ | C |
| 4 | E | C♯ | | 4 | A♭ | F |
| 5 | B | G♯ | | 5 | D♭ | B♭ |
| 6 | F♯ | D♯ | | 6 | G♭ | E♭ |
| 7 | C♯ | A♯ | | 7 | C♭ | A♭ |

## The circle of fifths

Put the twelve major keys in a ring so that neighbours are a fifth apart. Each step clockwise, a fifth up, adds one
sharp or takes away one flat. Each step anticlockwise, a fifth down, does the opposite. Inside the ring sit the
relative minors. Click any key to see its scale and hear its chord:

{{circle}}

- **Neighbours share six of their seven notes.** G major is C major with F raised to F♯; F major is C major with
  B lowered to B♭. Keys next to each other are **closely related**: their chords overlap, and music moves between
  them easily.
- **A key's I, IV and V chords are its two neighbours.** C's IV is F (one step anticlockwise) and its V is G (one
  step clockwise).
- **Progressions often travel round it.** vi–ii–V–I in C, Am Dm G C, moves one step anticlockwise each time,
  falling by fifths into home.
- **At the bottom the sharps and flats meet:** F♯ major with six sharps is the same keys as G♭ major with six
  flats.

:::math Why each fifth up adds exactly one sharp
- Take the major scale on G, a fifth above C. Its notes are C major's, except that it needs a leading tone a half
  step under G: F♯ instead of F.
- In general, the new key's 7th degree is the old key's 4th, raised. Everything else stays.
- Twelve steps round bring you back to the start, because twelve fifths make seven octaves. In equal temperament
  that is exact; with pure fifths you would miss by the Pythagorean comma and the circle would become a spiral
  (chapter 4).
:::

## Enharmonic keys

On a piano some keys come in two spellings: **F♯ major** (6 sharps) is the same keys as **G♭ major** (6 flats);
**C♯ major** (7 sharps) is **D♭ major** (5 flats). Musicians pick the spelling with fewer accidentals, or the one
that fits where the music is going. The same choice exists for chord names: in A♭ major the chord on the 3rd degree
is Cm, and its notes are spelled C E♭ G, not B♯ D♯ F♯♯ (a double sharp, two half steps up). pianoviz writes flats in flat keys and sharps in sharp keys
for the same reason.

## Finding a song's key

- **By ear.** Find the note that feels like home: hum the note the song could stop on. The chord it ends on is
  usually the tonic chord.
- **From the chords.** Which major scale contains most of them? Which chord comes most often, and at the ends of
  phrases? A major V chord in an otherwise minor-looking song points to minor (chapter 7).
- **The hard case: relatives.** C major and A minor use the same notes. Only which chord feels like home decides.

**How pianoviz does it.** It adds up how much each of the twelve notes sounds through the whole song, ignoring the
octave, and compares that profile with a typical profile for each of the 24 major and minor keys. These profiles
come from listening experiments by Carol Krumhansl and Edward Kessler (1982): in a major key the tonic is heard as
fitting best, then the 5th and the 3rd, then the other scale notes, and the notes outside the scale least. The key
whose profile matches best wins. This is the Krumhansl–Schmuckler method, and it is right for most songs. It
stumbles on songs that sit between relatives, and on songs that change key.

## Your songs' keys

{{songs keys}}

{{lesson keys}}
