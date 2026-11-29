from pianoviz.instruments.piano import KeyboardLayout, is_black


def test_key_counts():
    kb = KeyboardLayout(1920)
    assert len(kb.white_keys()) == 52
    assert len(kb.black_keys()) == 36


def test_white_keys_tile_the_width():
    kb = KeyboardLayout(1920)
    spans = [kb.span(p) for p in kb.white_keys()]
    assert spans[0][0] == 0 and spans[-1][1] == 1920
    assert all(a[1] == b[0] for a, b in zip(spans, spans[1:]))


def test_black_keys_straddle_their_neighbours():
    kb = KeyboardLayout(1920)
    for p in kb.black_keys():
        x0, x1 = kb.span(p)
        below, above = kb.span(p - 1), kb.span(p + 1)
        assert x1 - x0 < below[1] - below[0]
        assert below[0] < x0 < below[1]
        assert above[0] < x1 < above[1]


def test_is_black():
    assert [is_black(p) for p in (21, 22, 60, 61, 66, 108)] == [False, True, False, True, True, False]
