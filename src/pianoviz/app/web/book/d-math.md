## Ratios and fractions

A **ratio** compares two frequencies: 3:2 means the upper note swings 3 times while the lower swings 2, so it is
3/2 = 1.5 times as fast. Ratios describe intervals independently of the actual pitch: any fifth is 3:2, whether
from C or from F♯.

**Stacking intervals multiplies their ratios.** A fifth then a fourth: 3/2 · 4/3 = 2, an octave. Two pure fifths:
3/2 · 3/2 = 9/4, a ninth; down an octave, 9/8, a whole step. **Going down divides**: a fifth down is · 2/3.

:::math Worked: the major third from fifths
- Four fifths up: (3/2)^(4) = 81/16. Two octaves down: 81/16 / 4 = 81/64 = {{decimal 81:64}}.
- The pure major third is 5/4 = 1.25. The ratio between them, (81/64) / (5/4) = 81/80 = {{decimal 81:80}}, is the
  syntonic comma (chapter 4).
:::

## Powers and roots

A **power** repeats a multiplication: 2^(3) = 2 · 2 · 2 = 8. A negative power divides: 2^(−1) = 1/2. A
**root** undoes a power: the twelfth root of 2, written 2^(1/12), is the number that gives 2 when multiplied by
itself twelve times, about {{ratio 1}}.

Powers make the piano's tuning simple to state: n half steps are 2^(n/12). Seven half steps: 2^(7/12) = {{ratio 7}}.
Twelve: 2^(1) = 2, an octave. Minus twelve: 1/2.

## Logarithms

A **logarithm** asks the opposite question: *how many times?* log_(2) 8 = 3, because 2 must be multiplied 3 times to
make 8. The ear works this way: it hears equal ratios as equal steps, so pitch and loudness are both measured with
logarithms.

- **log_(2)** counts octaves: log_(2)(880 / 220) = log_(2) 4 = 2 octaves.
- **log_(10)** counts powers of ten; decibels use it (chapter 1).
- Converting: log_(2) x = log_(10) x / log_(10) 2 ≈ 3.32 · log_(10) x.
- Logarithms turn multiplying into adding: log(a · b) = log a + log b. That's why cents add when intervals stack.

## Cents

**Cents** put an interval on a logarithmic ruler: 1,200 to the octave, 100 to the equal half step.

:::math Cents, both ways
- From a ratio: cents = 1200 · log_(2)(ratio). The fifth 3:2: {{cents 3:2}} cents. The major third 5:4: {{cents 5:4}}.
- Back to a ratio: ratio = 2^(cents / 1200). 100 cents: {{ratio 1}}.
- Comparing: the piano's major third (400) minus the pure one: {{tempered 5:4 4}} cents.
- Adding: a fifth plus a fourth, {{cents 3:2}} + {{cents 4:3}} = {{cents 2:1}} cents, an octave.
:::

## The formulas of this book

| What | Formula | Example |
|---|---|---|
| Frequency of key n | f = 440 · 2^((n − 69)/12) | middle C (60): {{hz C4}} Hz |
| Key of a frequency | n = 69 + 12 · log_(2)(f / 440) | 440 Hz: 69 |
| Period | T = 1 / f | A4: {{period A4}} ms |
| Wavelength | λ = 343 / f (metres) | A4: {{wavelength A4}} m |
| Cents of a ratio | 1200 · log_(2)(r) | 3:2: {{cents 3:2}} |
| Beats between two tones | abs(f_(1) − f_(2)) | 440 and 444 Hz: 4 a second |
| Decibels | 20 · log_(10)(p / p_(0)) | twice the pressure: +6 dB |
| Seconds per beat | 60 / BPM | 120 BPM: 0.5 s |
