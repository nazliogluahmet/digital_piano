// A metronome: clicks on a song's own beats (in the player) or at a steady tempo (on the Learn page).
// Clicks are Web Audio blips scheduled a little ahead, so they stay in time whatever the frame rate.

export const CLICK_AHEAD = 0.25; // s of clicks scheduled ahead of time

/** Song beats in (from, to] of song time, each {t, accent} (accent on the first beat of a bar). */
export function songClicks(beats, downbeatSet, from, to) {
  const out = [];
  for (const b of beats) {
    if (b > to) break;
    if (b > from) out.push({ t: b, accent: downbeatSet.has(b.toFixed(4)) });
  }
  return out;
}

/** Ticks of a steady metronome started at `start` (s), from after `from` up to `to`: {t, accent, beat}. */
export function steadyTicks(bpm, perBar, start, from, to) {
  const step = 60 / bpm;
  const out = [];
  let k = Math.max(0, Math.floor((from - start) / step) + 1);
  for (let t = start + k * step; t <= to; t = start + ++k * step) {
    out.push({ t, accent: k % perBar === 0, beat: k % perBar });
  }
  return out;
}

/** Tempo from taps (times in s): the median gap of the last few, as BPM; null for fewer than 2 taps. */
export function tapBpm(taps) {
  const recent = taps.slice(-6);
  if (recent.length < 2) return null;
  const gaps = recent.slice(1).map((t, i) => t - recent[i]).sort((a, b) => a - b);
  const median = gaps[Math.floor(gaps.length / 2)];
  return median > 0 ? Math.round(60 / median) : null;
}

/** One click at audio time `when`: higher and louder on the first beat of a bar. */
export function playClick(ctx, when, accent = false) {
  const osc = ctx.createOscillator();
  const gain = ctx.createGain();
  osc.type = "square";
  osc.frequency.value = accent ? 1760 : 1175;
  gain.gain.setValueAtTime(0.0001, when);
  gain.gain.exponentialRampToValueAtTime(accent ? 0.35 : 0.2, when + 0.002);
  gain.gain.exponentialRampToValueAtTime(0.0001, when + 0.05);
  osc.connect(gain).connect(ctx.destination);
  osc.start(when);
  osc.stop(when + 0.06);
}
