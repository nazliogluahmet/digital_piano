from pianoviz.hands import assign_hands
from pianoviz.model import NoteEvent


def test_bass_and_melody_split():
    notes = []
    for i in range(8):
        t = i * 0.5
        notes.append(NoteEvent(36 + (i % 2) * 7, t, t + 0.45, 70))
        notes.append(NoteEvent(72 + (i % 3) * 2, t, t + 0.45, 80))
    assign_hands(notes)
    assert all(n.hand == "L" for n in notes if n.pitch < 50)
    assert all(n.hand == "R" for n in notes if n.pitch > 70)


def test_scale_through_middle_c_stays_in_right_hand():
    notes = [NoteEvent(48, 0.0, 4.0, 70)]  # left hand holds C3
    scale = [67, 65, 64, 62, 60, 59, 57, 59, 60, 62, 64]
    notes += [NoteEvent(p, 0.25 * (i + 1), 0.25 * (i + 2), 80) for i, p in enumerate(scale)]
    assign_hands(notes)
    assert notes[0].hand == "L"
    assert [n.hand for n in notes[1:]] == ["R"] * len(scale)
