// The basics course: short lessons with keyboard pictures, each ending in exercises the piano checks.
// A figure: {from, to (MIDI pitches shown), marks: {pitch: label}, play: "together" | "up"}.
// An exercise's `solution` is the key events that solve it: the "Show me" button plays it, and a
// test plays every solution through the checker. `book` is the Book chapter that explains the why.

const press = (...pitches) => [...pitches.map((p) => ["on", p]), ...pitches.map((p) => ["off", p])];
const oneByOne = (...pitches) => pitches.flatMap((p) => [["on", p], ["off", p]]);
const marks = (pitches, labels) => Object.fromEntries(pitches.map((p, i) => [p, labels[i]]));

export const LESSONS = [
  {
    id: "keyboard",
    book: "octaves",
    title: "The keyboard",
    sections: [
      {
        text: [
          "The piano repeats the same 12 keys from bottom to top: 7 white and 5 black. The black keys come in groups of two and three, and that's how you find your way.",
          "The white key just left of a group of two black keys is C. From there the white keys are C D E F G A B, then C again: one octave higher.",
        ],
        figure: { from: 60, to: 71, marks: marks([60, 62, 64, 65, 67, 69, 71], ["C", "D", "E", "F", "G", "A", "B"]), play: "up" },
      },
      {
        text: [
          "Middle C is the C near the middle of the keyboard. Its full name is C4: the number says which octave. The next C up is C5.",
          "A black key is named after a white neighbour: with ♯ (sharp) after the key to its left, or ♭ (flat) after the key to its right. The black key between C and D is C♯, which is the same key as D♭.",
        ],
        figure: { from: 60, to: 64, marks: marks([60, 61, 62], ["C4", "C♯ / D♭", "D"]) },
      },
    ],
    exercises: [
      { type: "keys", pitches: [60], text: "Play middle C (C4).", solution: press(60) },
      { type: "any-key", pcs: [5], text: "Play any F: the white key left of a group of three black keys.", solution: press(53) },
      { type: "keys", pitches: [61], text: "Play C♯4: the black key just right of middle C.", solution: press(61) },
    ],
  },
  {
    id: "intervals",
    book: "intervals",
    title: "Half steps, whole steps and intervals",
    sections: [
      {
        text: [
          "A half step (or semitone) is the very next key, black or white. A whole step is two half steps: C to D, or E to F♯.",
          "The distance between two notes is an interval, counted in half steps. The ones you'll meet most: minor third (3), major third (4), perfect fourth (5), perfect fifth (7) and the octave (12).",
        ],
        figure: { from: 60, to: 72, marks: marks([60, 64, 67, 72], ["C", "E: major third", "G: fifth", "C: octave"]), play: "up" },
      },
    ],
    exercises: [
      { type: "interval", semitones: 4, text: "Play a major third: two keys 4 half steps apart (C and E, for example).", solution: press(60, 64) },
      { type: "interval", semitones: 3, text: "Play a minor third: 3 half steps (A and C, for example).", solution: press(57, 60) },
      { type: "interval", semitones: 7, text: "Play a perfect fifth: 7 half steps (D and A, for example).", solution: press(62, 69) },
      { type: "keys", pitches: [60, 72], text: "Play C4 and C5 together: an octave.", solution: press(60, 72) },
    ],
  },
  {
    id: "major-scale",
    book: "major-scale",
    title: "The major scale",
    sections: [
      {
        text: [
          "A major scale follows the pattern whole – whole – half – whole – whole – whole – half. Starting on C it needs only white keys: C D E F G A B C.",
        ],
        figure: { from: 60, to: 72, marks: marks([60, 62, 64, 65, 67, 69, 71, 72], ["1", "2", "3", "4", "5", "6", "7", "8"]), play: "up" },
      },
      {
        text: [
          "Start the same pattern on G and one black key comes in: G A B C D E F♯ G. The pattern is what makes it sound major, whatever key you start on.",
        ],
        figure: { from: 55, to: 67, marks: marks([55, 57, 59, 60, 62, 64, 66, 67], ["G", "A", "B", "C", "D", "E", "F♯", "G"]), play: "up" },
      },
    ],
    exercises: [
      { type: "sequence", pcs: [0, 2, 4, 5, 7, 9, 11, 0], ascending: true, text: "Play the C major scale upwards, from a C to the next C.", solution: oneByOne(60, 62, 64, 65, 67, 69, 71, 72) },
      { type: "sequence", pcs: [7, 9, 11, 0, 2, 4, 6, 7], ascending: true, text: "Play the G major scale upwards (remember F♯).", solution: oneByOne(55, 57, 59, 60, 62, 64, 66, 67) },
    ],
  },
  {
    id: "keys",
    book: "keys",
    title: "Keys and key signatures",
    sections: [
      {
        text: [
          "A song in G major uses mostly the notes of the G major scale, and G sounds like home. The key signature lists the sharps or flats a key needs: G major has one (F♯), D major two (F♯ and C♯), F major one flat (B♭).",
          "Going up a fifth adds a sharp: C (none), G (1), D (2), A (3), E (4). Going down a fifth adds a flat: F (1), B♭ (2), E♭ (3), A♭ (4). That is the circle of fifths.",
          "The player shows each song's key at the top right; Fly On, for example, is in A♭ major.",
        ],
        figure: { from: 65, to: 77, marks: marks([65, 67, 69, 70, 72, 74, 76, 77], ["F", "G", "A", "B♭", "C", "D", "E", "F"]), play: "up" },
      },
    ],
    exercises: [
      { type: "choice", text: "How many sharps does D major have?", options: ["None", "One", "Two", "Three"], answer: 2 },
      { type: "choice", text: "Which key has one flat?", options: ["G major", "F major", "D major", "C major"], answer: 1 },
      { type: "sequence", pcs: [5, 7, 9, 10, 0, 2, 4, 5], ascending: true, text: "Play the F major scale upwards (one black key: B♭).", solution: oneByOne(65, 67, 69, 70, 72, 74, 76, 77) },
    ],
  },
  {
    id: "triads",
    book: "chords",
    title: "Triads: major and minor chords",
    sections: [
      {
        text: [
          "A triad is three notes: a root, the third above it and the fifth. Major is the root plus 4 half steps plus 3 more: C E G. Minor is the root plus 3 plus 4: A C E. Major sounds bright, minor darker.",
        ],
        figure: { from: 57, to: 67, marks: marks([60, 64, 67], ["C", "E", "G"]), play: "together" },
      },
      {
        text: [
          "In a major key, the chords built on scale steps 1, 4 and 5 are major and those on 2, 3 and 6 are minor; step 7 gives a diminished chord. In C major that's C, Dm, Em, F, G, Am and Bdim.",
        ],
        figure: { from: 55, to: 67, marks: marks([57, 60, 64], ["A", "C", "E"]), play: "together" },
      },
    ],
    exercises: [
      { type: "chord", root: 0, quality: "maj", text: "Play C major (C E G).", solution: press(60, 64, 67) },
      { type: "chord", root: 9, quality: "min", text: "Play A minor (A C E).", solution: press(57, 60, 64) },
      { type: "chord", root: 5, quality: "maj", text: "Play F major.", solution: press(53, 57, 60) },
      { type: "chord", root: 2, quality: "min", text: "Play D minor.", solution: press(50, 53, 57) },
    ],
  },
  {
    id: "sevenths",
    book: "chord-symbols",
    title: "Seventh chords",
    sections: [
      {
        text: [
          "Stack one more third on a triad and you get a seventh chord. maj7 is a major triad plus the major seventh: C E G B, soft and dreamy. 7 is a major triad plus the minor seventh: G B D F, which wants to move on. m7 is a minor triad plus the minor seventh: A C E G, mellow.",
          "Coldplay piano covers are full of maj7 and add9 chords: the extra note adds colour without changing the chord's role.",
        ],
        figure: { from: 59, to: 72, marks: marks([60, 64, 67, 71], ["C", "E", "G", "B"]), play: "together" },
      },
    ],
    exercises: [
      { type: "chord", root: 0, quality: "maj7", text: "Play Cmaj7 (C E G B).", solution: press(60, 64, 67, 71) },
      { type: "chord", root: 7, quality: "7", text: "Play G7 (G B D F).", solution: press(55, 59, 62, 65) },
      { type: "chord", root: 9, quality: "m7", text: "Play Am7 (A C E G).", solution: press(57, 60, 64, 67) },
    ],
  },
  {
    id: "inversions",
    book: "voicings",
    title: "Inversions and slash chords",
    sections: [
      {
        text: [
          "A chord's notes can be stacked in any order. With the root lowest it's in root position; with the third lowest it's the first inversion, with the fifth lowest the second inversion. It's still the same chord, but it sounds lighter or heavier.",
          "A slash chord names the bass note: C/E is a C chord with E as its lowest note. The player names chords this way.",
        ],
        figure: { from: 52, to: 64, marks: marks([52, 55, 60], ["E (bass)", "G", "C"]), play: "together" },
      },
    ],
    exercises: [
      { type: "chord", root: 0, quality: "maj", bass: 4, text: "Play C/E: a C major chord with E as the lowest note.", solution: press(52, 55, 60) },
      { type: "chord", root: 7, quality: "maj", bass: 11, text: "Play G/B: G major with B lowest.", solution: press(47, 50, 55) },
    ],
  },
  {
    id: "roman",
    book: "harmony",
    title: "Chords in a key and Roman numerals",
    sections: [
      {
        text: [
          "Number the chords by the scale step they're built on. In C major: I = C, ii = Dm, iii = Em, IV = F, V = G, vi = Am, vii° = Bdim. Capitals are major chords, small letters minor.",
          "The numbers work in every key. I – V – vi – IV is C – G – Am – F in C major and G – D – Em – C in G major. That four-chord loop runs through countless pop songs.",
        ],
        figure: { from: 55, to: 69, marks: marks([60, 64, 67], ["I: C", "E", "G"]), play: "together" },
      },
    ],
    exercises: [
      {
        type: "progression", chords: [{ root: 0, quality: "maj" }, { root: 7, quality: "maj" }, { root: 9, quality: "min" }, { root: 5, quality: "maj" }],
        text: "Play I – V – vi – IV in C major: C, G, Am, F, one after the other.",
        solution: [...press(60, 64, 67), ...press(55, 59, 62), ...press(57, 60, 64), ...press(53, 57, 60)],
      },
      {
        type: "progression", chords: [{ root: 7, quality: "maj" }, { root: 2, quality: "maj" }, { root: 4, quality: "min" }, { root: 0, quality: "maj" }],
        text: "Now the same loop in G major: G, D, Em, C.",
        solution: [...press(55, 59, 62), ...press(50, 54, 57), ...press(52, 55, 59), ...press(48, 52, 55)],
      },
    ],
  },
  {
    id: "reading",
    book: "reading",
    title: "Reading notes on the staff",
    sections: [
      {
        text: [
          "Sheet music shows pitch as height on five lines, the staff, and time from left to right. Each line and each space between two lines is one white key: higher on the staff, higher on the piano.",
          "The treble clef is for the right hand. Its curl circles the second line from the bottom, G4. So the lines are E G B D F (\"Every Good Boy Does Fine\") and the spaces F A C E.",
        ],
        staff: { clef: "treble", notes: [64, 67, 71, 74, 77], labels: ["E", "G", "B", "D", "F"] },
      },
      {
        text: [
          "The bass clef is for the left hand. Its two dots sit on either side of the fourth line, F3. So the lines are G B D F A (\"Good Boys Do Fine Always\") and the spaces A C E G.",
        ],
        staff: { clef: "bass", notes: [43, 47, 50, 53, 57], labels: ["G", "B", "D", "F", "A"] },
      },
      {
        text: [
          "Middle C sits on a short extra line (a ledger line) just below the treble staff, and just above the bass staff: that's where the two staves meet. A ♯ in front of a note raises it to the black key on its right.",
        ],
        staff: { clef: "treble", notes: [60, 61], labels: ["C4", "C♯4"] },
      },
    ],
    exercises: [
      { type: "keys", pitches: [67], staff: { clef: "treble", notes: [67] }, text: "Play this note.", solution: press(67) },
      { type: "keys", pitches: [72], staff: { clef: "treble", notes: [72] }, text: "And this one.", solution: press(72) },
      { type: "keys", pitches: [53], staff: { clef: "bass", notes: [53] }, text: "Now in the bass clef: play this note.", solution: press(53) },
      { type: "keys", pitches: [48], staff: { clef: "bass", notes: [48] }, text: "And this one.", solution: press(48) },
      { type: "keys", pitches: [60, 64, 67], staff: { clef: "treble", notes: [60, 64, 67], chord: true }, text: "Notes stacked on top of each other are played together. Play this chord.", solution: press(60, 64, 67) },
      { type: "choice", text: "Which note is on the middle line of the treble staff?", options: ["G4", "B4", "D5", "C5"], answer: 1 },
    ],
  },
  {
    id: "lengths",
    book: "rhythm",
    title: "Note lengths and rests",
    sections: [
      {
        text: [
          "A note's shape says how long it lasts, counted in beats; in 4/4 time a bar holds four. A whole note (open, no stem) lasts 4 beats, a half note (open, with a stem) 2, a quarter note (filled) 1, an eighth note (with a flag, or joined to others by a beam) half a beat, and a sixteenth a quarter of a beat.",
          "A dot after a note makes it half as long again: a dotted half note lasts 3 beats. Each length has its rest, the same length of silence.",
        ],
        staff: { clef: "treble", bars: [[[67, "half"], [67, "quarter"], [null, "quarter"]], [[67, "eighth"], [69, "eighth"], [71, "eighth"], [72, "eighth"], [74, "half"]], [[72, "half."], [null, "quarter"]]] },
      },
      {
        text: [
          "A curved line joining two notes of the same pitch is a tie: play the note once and hold it for both lengths. The sheet music in the app uses ties a lot, wherever a held note crosses a bar line.",
        ],
      },
    ],
    exercises: [
      { type: "choice", text: "How many beats does a dotted half note last?", options: ["2", "3", "4", "1½"], answer: 1 },
      { type: "choice", text: "In 4/4 time, how many eighth notes fill a bar?", options: ["4", "6", "8", "16"], answer: 2 },
      { type: "choice", text: "Two notes of the same pitch joined by a curved line are…", options: ["played twice", "a tie: played once, held for both", "a chord", "a rest"], answer: 1 },
    ],
  },
  {
    id: "pedal",
    book: "sound",
    title: "The sustain pedal",
    sections: [
      {
        text: [
          "The right pedal lifts the dampers off the strings: notes keep ringing after you let go of the keys. Covers like these use it almost all the time, which is why audio transcription hears long notes.",
          "Change the pedal with each new chord: play the new chord, then lift the pedal and press it again straight away (legato pedalling). Lift too early and there's a gap; too late and the two chords blur together.",
        ],
      },
    ],
    exercises: [
      {
        type: "pedal-chord", root: 0, quality: "maj",
        text: "Hold the pedal down, play a C major chord, then let go of the keys: the chord keeps sounding.",
        solution: [["pedal", true], ...press(60, 64, 67)],
      },
    ],
  },
];
