from pianoviz.model import ChordEvent, NoteEvent, PedalEvent, Score


def test_score_round_trip(tmp_path):
    score = Score(
        source="song.mp3", duration=12.5, transcriber="bytedance",
        notes=[NoteEvent(60, 0.5, 1.0, 80, "R"), NoteEvent(36, 0.5, 2.0, 70, "L")],
        pedals=[PedalEvent(0.4, 2.1)],
        beats=[0.5, 1.0], downbeats=[0.5], tempo=120.0, key="C major",
        chords=[ChordEvent(0.5, 2.0, "C/E", 0, "maj", 4)],
    )
    path = tmp_path / "x.score.json"
    score.save(path)
    assert Score.load(path) == score
