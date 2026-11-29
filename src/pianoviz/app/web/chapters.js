// pianoviz app: the theory book's chapters in reading order. Each chapter's text is a Markdown file in
// book/ (see book.js for what it may hold); `outline` marks one that so far only has its planned sections.

export const PARTS = [
  "Part I: Sound and tuning",
  "Part II: Notes and scales",
  "Part III: Chords and harmony",
  "Part IV: Time",
  "Part V: At the keyboard",
  "Appendices",
];

// files sort in reading order: 01-sound.md … 23-reading.md, then a-chord-sheet.md … e-glossary.md
const fileOf = (number, id) => `${/^\d+$/.test(number) ? number.padStart(2, "0") : number.toLowerCase()}-${id}.md`;
const chapter = (part, number, id, title, outline = true) => ({ part, number, id, title, file: fileOf(number, id), outline });

export const CHAPTERS = [
  chapter(0, "1", "sound", "What a note is", false),
  chapter(0, "2", "octaves", "Octaves and the twelve notes", false),
  chapter(0, "3", "overtones", "Overtones: why notes belong together", false),
  chapter(0, "4", "tuning", "Tuning systems: why twelve is a compromise", false),
  chapter(1, "5", "intervals", "Intervals in depth", false),
  chapter(1, "6", "major-scale", "The major scale and its degrees", false),
  chapter(1, "7", "minor", "Minor", false),
  chapter(1, "8", "keys", "Keys and the circle of fifths", false),
  chapter(1, "9", "modes", "Modes, pentatonic and blues", false),
  chapter(1, "10", "beyond-twelve", "Beyond twelve notes", false),
  chapter(2, "11", "chords", "Building chords", false),
  chapter(2, "12", "chord-symbols", "Chord colours and symbols", false),
  chapter(2, "13", "voicings", "Voicings and voice leading", false),
  chapter(2, "14", "harmony", "Chords in a key", false),
  chapter(2, "15", "progressions", "Cadences and famous progressions", false),
  chapter(2, "16", "beyond-the-key", "Beyond the key", false),
  chapter(2, "17", "jazz", "Jazz harmony", false),
  chapter(3, "18", "meter", "Beat, meter and tempo", false),
  chapter(3, "19", "rhythm", "Rhythm and accompaniment", false),
  chapter(4, "20", "fingering", "Hand shapes and fingerings", false),
  chapter(4, "21", "melody", "Melody", false),
  chapter(4, "22", "form", "Song form", false),
  chapter(4, "23", "reading", "Reading sheet music", false),
  chapter(5, "A", "chord-sheet", "Chord-symbol cheat sheet", false),
  chapter(5, "B", "all-keys", "All the keys", false),
  chapter(5, "C", "frequencies", "Frequencies of the 88 keys", false),
  chapter(5, "D", "math", "Math toolbox", false),
  chapter(5, "E", "glossary", "Glossary", false),
];

/** "chapter 7" or "appendix C". */
export const chapterLabel = (c) => (/^\d+$/.test(c.number) ? `chapter ${c.number}` : `appendix ${c.number}`);
