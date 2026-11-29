## The octave: twice the frequency

Play A3, A4 and A5, one after another:

{{keys A3 A4 A5 | labels=A3,A4,A5}}

They are 220, 440 and 880 Hz: each exactly twice the one below. Two notes whose frequencies are in the ratio 2:1
sound so alike that music gives them the same letter. That distance is the **octave**, and every one of the
88 keys has its twin an octave up, at twice the frequency:

| Key | A0 | A1 | A2 | A3 | A4 | A5 | A6 | A7 |
|---|---|---|---|---|---|---|---|---|
| Hz | {{hz A0}} | {{hz A1}} | {{hz A2}} | {{hz A3}} | {{hz A4}} | {{hz A5}} | {{hz A6}} | {{hz A7}} |

Look at what "the same step" means here. From A3 to A4 the frequency goes up by 220 Hz; from A4 to A5 by
440 Hz. Both sound like exactly one octave. **The ear hears ratios, not differences**: going up an octave
always means *times two*, however high you are. This is the most important idea in the whole of Part I.

Why does twice the frequency sound like "the same note, higher"? Every overtone of the upper note is already an
overtone of the lower one (chapter 3), so the two blend almost into one.

## Twelve steps to the octave

The piano divides every octave into **12 half steps** (semitones), the twelve keys from one C to the next.
For every half step to sound the same size, each must be the same *ratio*, not the same number of hertz. Call
that ratio r. Twelve of them make an octave, so r^(12) = 2, and r is the twelfth root of 2:

r = 2^(1/12) ≈ {{ratio 1}}

Each key is about 6 % higher in frequency than the one below it. A note n half steps above another has
r^(n) = 2^(n/12) times its frequency.

:::math Stepping by half steps
- 1 half step: 2^(1/12) = {{ratio 1}}. 2 half steps (a whole step): 2^(2/12) = {{ratio 2}}.
- 4 half steps (a major third): {{ratio 4}}. 7 half steps (a fifth): {{ratio 7}}. 12: {{ratio 12}}.
- Going down is dividing: 9 half steps down is 2^(−9/12) = {{ratio -9}}.
- Example: E4 is 7 half steps above A3, so f(E4) = 220 · {{ratio 7}} = {{hz E4}} Hz.
:::

This way of tuning, with all half steps equal, is **equal temperament**. Every piano today is tuned close to it.
It is a compromise, and chapter 4 explains what it gives up.

## A formula for every key

Number the keys the way MIDI and pianoviz do: middle C (C4) is 60, the A above it 69, and each half step adds
one. The piano runs from A0 = 21 to C8 = 108. Then the frequency of key n is:

f(n) = 440 · 2^((n − 69)/12)

A4 (n = 69) gives 440 · 2^(0) = 440. Every 12 numbers up doubles it.

:::math Using the formula, both ways
- Middle C: n = 60, so n − 69 = −9 and f = 440 · 2^(−9/12) = 440 · {{ratio -9}} = {{hz C4}} Hz.
- From a frequency to a key: n = 69 + 12 · log_(2)(f / 440).
- For 100 Hz: 69 + 12 · log_(2)(100 / 440) = 69 − 25.65 = 43.35. Key 43 is G2, key 44 is G♯2: 100 Hz lies
  about a third of the way from G2 to G♯2.
- pianoviz uses exactly this: the transcriber names notes by these numbers, and the laptop sound in the player
  and in this book turns them back into frequencies with this formula.
:::

One octave of the keyboard, worked out by the formula:

{{frequencies C4 C5}}

## Note names and numbers

- **Seven letters** name the white keys: C D E F G A B, then C again.
- **Black keys** are named after a white neighbour: ♯ (sharp) means one half step up, ♭ (flat) one half step
  down. The black key between C and D is C♯ or D♭: two names for one key (**enharmonic**). Which name is right
  depends on the key the music is in (chapter 8).
- **The octave number** changes at C, not at A: B3 is followed by C4. So the lowest keys are A0, A♯0 and B0,
  and the first C is C1.
- **Name to number:** n = 12 · (octave + 1) + the key's place in the octave, counting C = 0, C♯ = 1, … B = 11.
  F♯3 is 12 · 4 + 6 = 54.

{{keys C4 C#4 D4 D#4 E4 F4 F#4 G4 G#4 A4 A#4 B4 | labels=60,61,62,63,64,65,66,67,68,69,70,71}}

Why seven letters for twelve keys? The letters follow the major scale, which uses seven of the twelve notes
(chapter 6). The black keys came later, as in-between notes.

{{lesson keyboard}}

## Cents: measuring small differences

A half step is too coarse for talking about tuning, so each one is divided into 100 **cents**. An octave is
1,200 cents, and every equal half step exactly 100. Like decibels, cents are logarithmic: a ratio becomes a
distance, and distances add. A fifth (700 cents) plus a fourth (500 cents) is an octave (1,200 cents), where
the ratios multiply: 3/2 · 4/3 = 2.

:::math From a ratio to cents and back
- cents = 1200 · log_(2)(f_(2) / f_(1)), and back: f_(2) / f_(1) = 2^(cents/1200).
- An octave, 2:1: 1200 · log_(2) 2 = {{cents 2:1}} cents.
- A pure fifth, 3:2 (chapter 3): 1200 · log_(2) 1.5 = {{cents 3:2}} cents. The piano's fifth is 700 cents:
  {{tempered 3:2 7 | digits=1}} cents from pure, too little to notice in a single chord.
- One cent is a ratio of 2^(1/1200) ≈ 1.00058. At A4 that is 440 → 440.25 Hz.
- Tuning to A = 442 Hz instead of 440 raises everything by {{cents 442:440 | digits=1}} cents.
:::

Trained ears notice a few cents' difference between two held notes, and piano tuners work to about a cent.
Chapter 4 uses cents to compare tuning systems.
