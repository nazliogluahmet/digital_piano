## Sound is moving air

When a hammer strikes a piano string, the string swings back and forth, hundreds of times a second. Each swing
pushes the air beside it, squeezing it a little, then lets it spread out again. These small pressure changes
travel through the room at about 343 metres a second and move your eardrum in the same pattern. That movement
is what you hear.

The number of swings each second is the **frequency**, measured in **hertz** (Hz): 1 Hz is one swing a second.
The time one swing takes is the **period**. The A above middle C swings 440 times a second:

{{wave A4 | ms=10}}

The picture shows 10 milliseconds of it: four and a bit swings. Press ▶ to hear it as a pure tone, the
simplest sound there is, with nothing but this one frequency in it.

:::math Frequency, period and wavelength
- The period is one over the frequency: T = 1 / f. For A4, T = 1 / 440 s = {{period A4}} ms.
- While one swing happens, the wave travels on at v ≈ 343 m/s, so each swing stretches over λ = v / f in
  the air (the **wavelength**). For A4 that's {{wavelength A4}} m.
- The lowest piano key, A0 ({{hz A0}} Hz), makes waves {{wavelength A0}} m long; the highest, C8, only
  {{wavelength C8 | digits=3}} m. That is why bass notes spread round corners and through walls, while high
  notes stay in the room.
:::

## Pitch, loudness and tone colour

Three things describe a note you hear.

**Pitch** follows the frequency: faster swings sound higher. By international agreement the A above middle C
(A4) is 440 Hz, and a piano is tuned outwards from it. Some orchestras tune a little higher, to 442 Hz.

**Loudness** follows how far the air is pushed: the size of the swing, its **amplitude**. Ears handle a huge
range: the loudest sound you can bear has about a million times the pressure swing of the softest you can
hear. So loudness is measured on a logarithmic scale, in **decibels** (dB), where each step multiplies
instead of adds.

:::math Decibels
- Level in dB = 20 · log_(10)(p / p_(0)), where p is the pressure swing and p_(0) = 20 micropascals, about the
  softest sound people hear.
- Twice the pressure is 20 · log_(10) 2 ≈ +6 dB; ten times is +20 dB; a million times is +120 dB.
- A sound that seems twice as loud is roughly 10 dB more. Hearing works in ratios, not differences: you will
  meet the same idea for pitch in the next chapter.
:::

**Tone colour** (timbre) is why a piano, a guitar and a voice sound different on the same note at the same
loudness. A real note is not one pure swing but many at once: the note's frequency plus fainter higher ones,
its **overtones** (chapter 3). Here is A3 as a pure tone, then with five overtones added:

{{wave A3 | ms=20}}

{{wave A3 | ms=20 | harmonics=6}}

Same pitch, same period, different shape, and a different sound. How the sound starts and dies matters too:
a piano note begins with the knock of the hammer and fades; a violin note can swell.

## Inside the piano

- **The key and the hammer.** Pressing a key throws a felt-covered hammer at the strings. It strikes and falls
  straight back, so the strings can ring freely.
- **The strings.** The lowest notes have one thick string wound with copper, the next ones two, and most notes
  three strings tuned to the same pitch.
- **The soundboard.** Strings alone are quiet: they are too thin to move much air. Their swinging passes through
  a wooden bridge into the soundboard, a large thin panel that moves far more air. It is the piano's
  loudspeaker.
- **The dampers.** A felt damper rests on each string. Pressing the key lifts it; letting go drops it back and
  stops the sound. The top octave and a half has no dampers: those short strings die away quickly on their own.

Once a string is struck it can only lose energy, so a piano note always fades. The one thing a pianist controls
about a single note is **how fast the hammer travels**: faster is louder and also brighter, because a hard
strike excites more overtones. The rest is *when* the damper comes back. A digital piano like the FP-10 has no
strings, but it follows the same rule: it measures how fast each key goes down and picks a piano sound to
match.

The **sustain pedal** lifts every damper at once. Notes ring on after you let go, and the other strings start
to ring along in sympathy, which gives the pedal its warm halo. That is why pianoviz keeps two times for each
note: when the key went up, and when the sound stopped.

{{lesson pedal}}

## What we can hear

Young ears hear from about 20 Hz to about 20,000 Hz (20 kHz); the top end comes down with age. The ear is most
sensitive between about 2,000 and 5,000 Hz, where speech is clearest.

The piano covers A0 ({{hz A0}} Hz) to C8 ({{hz C8}} Hz). Each octave doubles the frequency (the next chapter),
so the ear's range is about ten octaves and the piano's 88 keys a little over seven of them. At the very bottom
you hear the low notes mostly through their overtones, since the ear is weak there; at the top the notes are
short and bright.

[Appendix C](#frequencies) lists the frequency of every key.
