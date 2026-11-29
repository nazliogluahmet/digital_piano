// Small staff pictures for the reading lessons and the Book: a few notes as MusicXML, drawn by the same notation
// library as the sheet music. A figure: {clef: "treble" | "bass", notes: [pitches], chord?: bool,
// labels?: [text under each note]} (whole notes), or {clef, bars: [[[pitch | [pitches] | null, type], ...], ...]}
// for note lengths (null = a rest, an array = a chord; type like "quarter", "half." for dotted, "eighth3" for a
// triplet eighth). Options: flats (spell black keys as flats), time: [beats, beat type] to print the time signature.

const SHARP_STEPS = [["C", 0], ["C", 1], ["D", 0], ["D", 1], ["E", 0], ["F", 0], ["F", 1], ["G", 0], ["G", 1], ["A", 0], ["A", 1], ["B", 0]];
const FLAT_STEPS = [["C", 0], ["D", -1], ["D", 0], ["E", -1], ["E", 0], ["F", 0], ["G", -1], ["G", 0], ["A", -1], ["A", 0], ["B", -1], ["B", 0]];
const DIVISIONS = 12; // per quarter note, so triplets come out whole
const LENGTH = { whole: 48, half: 24, quarter: 12, eighth: 6, "16th": 3 };
const TRIPLET = "<time-modification><actual-notes>3</actual-notes><normal-notes>2</normal-notes></time-modification>";

/** "half." -> {base: "half", dotted: true, triplet: false, length: 36} (in twelfths of a quarter note). */
export function noteType(type) {
  const triplet = type.endsWith("3");
  const plain = triplet ? type.slice(0, -1) : type;
  const dotted = plain.endsWith(".");
  const base = dotted ? plain.slice(0, -1) : plain;
  if (!LENGTH[base]) return null;
  return { base, dotted, triplet, length: (LENGTH[base] * (dotted ? 3 : 2) * (triplet ? 2 : 3)) / 6 };
}

function noteXml(pitch, { chord = false, label = null, type = "whole", flats = false, tuplet = null } = {}) {
  const t = noteType(type);
  const tail = (accidental = "") => `<duration>${t.length}</duration><type>${t.base}</type>${t.dotted ? "<dot/>" : ""}`
    + accidental + (t.triplet ? TRIPLET : "") + (tuplet ? `<notations><tuplet type="${tuplet}" bracket="yes"/></notations>` : "");
  if (pitch === null) return `<note><rest/>${tail()}</note>`;
  const [step, alter] = (flats ? FLAT_STEPS : SHARP_STEPS)[pitch % 12];
  return "<note>" + (chord ? "<chord/>" : "")
    + `<pitch><step>${step}</step>${alter ? `<alter>${alter}</alter>` : ""}<octave>${Math.floor(pitch / 12) - 1}</octave></pitch>`
    + tail(alter ? `<accidental>${alter > 0 ? "sharp" : "flat"}</accidental>` : "")
    + (label ? `<lyric><text>${label.replace(/[<&>]/g, "")}</text></lyric>` : "") + "</note>";
}

/** One bar of [pitch | pitches | null, type]: chords stacked, triplets bracketed in threes. */
function barXml(bar, flats) {
  let inTriplet = 0;
  return bar.map(([p, type]) => {
    let tuplet = null;
    if (noteType(type).triplet) {
      tuplet = inTriplet === 0 ? "start" : inTriplet === 2 ? "stop" : null;
      inTriplet = (inTriplet + 1) % 3;
    }
    const pitches = Array.isArray(p) ? p : [p];
    return pitches.map((q, i) => noteXml(q, { type, flats, chord: i > 0, tuplet: i === 0 ? tuplet : null })).join("");
  }).join("");
}

/** MusicXML for a staff figure: each note in its own bar, all together as one chord, or given bars. */
export function staffXml({ clef = "treble", notes = [], chord = false, labels = [], bars: given = null, flats = false, time = null }) {
  const sign = clef === "bass" ? "<sign>F</sign><line>4</line>" : "<sign>G</sign><line>2</line>";
  const [beats, beatType] = time || [4, 4];
  const attributes = `<attributes><divisions>${DIVISIONS}</divisions><key><fifths>0</fifths></key>`
    + `<time${time ? "" : ' print-object="no"'}><beats>${beats}</beats><beat-type>${beatType}</beat-type></time><clef>${sign}</clef></attributes>`;
  const bars = given ? given.map((bar) => barXml(bar, flats))
    : chord ? [notes.map((p, i) => noteXml(p, { chord: i > 0, label: i === 0 ? labels[0] : null, flats })).join("")]
    : notes.map((p, i) => noteXml(p, { label: labels[i], flats }));
  return '<?xml version="1.0" encoding="UTF-8"?><score-partwise version="4.0">'
    + '<part-list><score-part id="P1"><part-name print-object="no">Piano</part-name></score-part></part-list><part id="P1">'
    + bars.map((b, i) => `<measure number="${i + 1}">${i === 0 ? attributes : ""}${b}</measure>`).join("")
    + "</part></score-partwise>";
}
