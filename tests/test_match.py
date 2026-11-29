"""The sound-match score: does the re-played song sound like the recording?"""

import json

import numpy as np
import pytest
import soundfile as sf

from pianoviz import cli
from pianoviz.match import SR, Match, compare, generated_audio, match_file, match_score
from pianoviz.model import NoteEvent, Score


def _song(shift=0, drop=0.0, seed=0) -> Score:
    """A small tune: a bass note and a chord every half second, over 12 seconds."""
    rng = np.random.default_rng(seed)
    notes = []
    for i in range(24):
        t = 0.5 * i
        chord = [(48, 55, 60, 64), (45, 52, 57, 60), (41, 48, 53, 57), (43, 50, 55, 59)][(i // 4) % 4]
        for p in chord:
            if rng.random() >= drop:
                notes.append(NoteEvent(p + shift, t, t + 0.45, 80))
    return Score(source="x.wav", duration=12.5, notes=notes)


@pytest.fixture(scope="module")
def tune():
    score = _song()
    return score, generated_audio(score)


def test_the_same_audio_matches_perfectly_and_the_numbers_are_in_range(tune):
    _, audio = tune
    m = compare(audio, audio)
    assert m.score > 0.95 and 0 <= m.pitch <= 1 and 0 <= m.chroma <= 1 and 0 <= m.rhythm <= 1


def test_wrong_notes_lower_the_match_and_the_more_the_lower(tune):
    _, original = tune
    scores = [compare(original, generated_audio(_song(drop=d, seed=1))).score for d in (0.0, 0.3, 0.7)]
    assert scores[0] > scores[1] > scores[2], scores
    off_key = compare(original, generated_audio(_song(shift=1))).score
    assert off_key < scores[0] - 0.2, "everything a semitone off is far from the recording"


def test_late_notes_lower_the_rhythm_and_a_different_tune_matches_nothing(tune):
    _, original = tune
    late = Score(source="x.wav", duration=12.5, notes=[NoteEvent(n.pitch, n.onset + 0.25, n.offset + 0.25, 80) for n in _song().notes])
    assert compare(original, generated_audio(late)).rhythm < compare(original, original).rhythm - 0.3
    other = Score(source="x.wav", duration=12.5, notes=[NoteEvent(70 + (i * 7) % 12, 0.3 * i, 0.3 * i + 0.25, 80) for i in range(40)])
    assert compare(original, generated_audio(other)).score < 0.25


def test_match_score_reads_the_recording_and_match_file_keeps_its_answer(tmp_path, tune):
    score, audio = tune
    wav = tmp_path / "tune.wav"
    sf.write(wav, audio, SR)
    score.source = str(wav)
    path = tmp_path / "tune.score.json"
    score.save(path)
    assert match_score(score).score > 0.9, "the score of a recording that is its own synthesis"
    first = match_file(path)
    assert first["match"] > 0.9 and first["seconds"] == 12 and (tmp_path / "tune.match.json").is_file()
    (tmp_path / "tune.match.json").write_text(json.dumps({**first, "match": 0.123}))
    assert match_file(path)["match"] == 0.123, "reused while neither the score nor the recording is newer"
    assert match_file(path, force=True)["match"] > 0.9


def test_the_command_prints_the_match_of_each_song(tmp_path, tune, capsys):
    score, audio = tune
    wav = tmp_path / "tune.wav"
    sf.write(wav, audio, SR)
    score.source = str(wav)
    score.save(tmp_path / "tune.score.json")
    cli.main([str(tmp_path / "tune.score.json"), "--match"])
    out = capsys.readouterr().out
    assert out.startswith("tune: match ") and "pitch" in out and "chroma" in out and "rhythm" in out
    with pytest.raises(SystemExit):
        cli.main([str(wav), "--match"])
    assert "takes *.score.json" in capsys.readouterr().err


def test_match_is_the_mean_of_its_three_numbers():
    assert Match(0.5, 0.8, 0.8).score == pytest.approx(0.7)
    assert Match(1, 1, 1).to_dict() == {"match": 1.0, "pitch": 1.0, "chroma": 1.0, "rhythm": 1.0}


def _pedalled_midi(path, pedal: bool):
    """One note struck at once and released at 0.3 s; with the pedal down from 0 to 3 s, or without."""
    import pretty_midi

    pm = pretty_midi.PrettyMIDI(initial_tempo=100)
    piano = pretty_midi.Instrument(program=0)
    piano.notes.append(pretty_midi.Note(90, 60, 0.0, 0.3))
    piano.notes.append(pretty_midi.Note(90, 67, 3.5, 3.8))
    if pedal:
        piano.control_changes += [pretty_midi.ControlChange(64, 127, 0.0), pretty_midi.ControlChange(64, 0, 3.0)]
    pm.instruments.append(piano)
    pm.write(str(path))


def test_a_pedalled_midi_file_sounds_with_the_pedal_and_keeps_the_key_release(tmp_path):
    """The synthesizer has no pedal of its own: the song's audio is made from the pedal-held notes."""
    from pianoviz.audio import load_audio

    results = {}
    for pedal in (True, False):
        folder = tmp_path / f"pedal-{pedal}"
        folder.mkdir()
        midi = folder / "played.mid"
        _pedalled_midi(midi, pedal)
        cli.main([str(midi), "-o", str(folder), "--no-video", "--no-hand-tracks"])
        score = Score.load(folder / "played.score.json")
        audio = load_audio(score.source, sr=8000)
        tail = float(np.abs(audio[int(1.0 * 8000):int(2.0 * 8000)]).max())  # a second after the key lifted
        results[pedal] = (score, tail)
    held, dry = results[True], results[False]
    assert held[1] > 10 * max(dry[1], 1e-4), f"with the pedal the note rings on ({held[1]:.4f} against {dry[1]:.4f})"
    first = held[0].notes[0]
    assert first.press == pytest.approx(0.3) and first.offset == pytest.approx(3.0), "key released at 0.3 s, sound held to 3 s"
    assert held[0].presses == "midi" and held[0].source.endswith("played.wav")
    assert dry[0].notes[0].offset == pytest.approx(0.3), "no pedal: the sound ends with the key"
    assert (folder.parent / "pedal-True" / "played.mid").is_file()


def test_processing_a_song_keeps_its_sound_match_and_the_library_shows_it(tmp_path, tune):
    from pianoviz.app.library import Library

    score, audio = tune
    out = tmp_path / "out" / "tune"
    out.mkdir(parents=True)
    wav = out / "tune.wav"
    sf.write(wav, audio, SR)
    score.source = str(wav)
    path = out / "tune.score.json"
    score.save(path)
    assert Library(tmp_path / "out").songs()[0].match is None, "not measured yet"
    cli.main([str(path), "--no-video", "--no-hand-tracks", "--no-player"])
    kept = json.loads((out / "tune.match.json").read_text())
    assert kept["match"] > 0.9
    library = Library(tmp_path / "out")
    assert library.songs()[0].match == pytest.approx(kept["match"])
    (out / "tune.match.json").write_text(json.dumps({**kept, "match": 0.5}))
    assert library.songs()[0].match == 0.5, "the library follows the file when it changes"
    (out / "tune.match.json").unlink()
    cli.main([str(path), "--no-video", "--no-hand-tracks", "--no-player", "--no-match"])
    assert not (out / "tune.match.json").exists(), "--no-match leaves it out"
