from pianoviz.cleanup import clean_notes
from pianoviz.model import NoteEvent


def test_drops_ghost_notes_and_fixes_overlaps():
    notes = [
        NoteEvent(60, 0.0, 0.01, 80),  # too short
        NoteEvent(62, 0.0, 0.5, 5),  # too quiet
        NoteEvent(15, 0.0, 0.5, 80),  # below the piano range
        NoteEvent(64, 0.0, 1.0, 80),
        NoteEvent(64, 0.5, 1.2, 80),  # re-struck while the first is still held
    ]
    out = clean_notes(notes)
    assert [(n.pitch, n.onset) for n in out] == [(64, 0.0), (64, 0.5)]
    assert out[0].offset <= 0.5
