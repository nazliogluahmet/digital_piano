from pianoviz.cli import main
from pianoviz.model import ChordEvent, NoteEvent, Score


def test_rerender_from_score_creates_output_dir(tmp_path, capsys):
    score = Score(source="missing.wav", duration=2.0, notes=[NoteEvent(60, 0.5, 1.0, 80, "R")],
                  chords=[ChordEvent(0.5, 1.0, "C", 0, "maj", 0)])
    src = tmp_path / "song.score.json"
    score.save(src)
    out = tmp_path / "new" / "dir"
    main([str(src), "-o", str(out), "--no-video"])
    assert out.is_dir()
    assert "C" in capsys.readouterr().out


def test_live_page_command(tmp_path, capsys):
    main(["--live", "-o", str(tmp_path / "live")])
    assert (tmp_path / "live" / "live.html").is_file()
    assert "Live page:" in capsys.readouterr().out
