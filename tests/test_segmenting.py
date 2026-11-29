"""Segment stitching checked with a fake model that reports which audio sample each frame saw."""

import numpy as np
import pytest

from pianoviz.transcribe.bytedance import HOP_SAMPLES, SEGMENT_SAMPLES, run_segments

FRAMES = SEGMENT_SAMPLES // HOP_SAMPLES


def fake_forward(segment: np.ndarray) -> dict[str, np.ndarray]:
    # frame j of a segment is centred on sample j * HOP (as with center=True), 1001 frames
    idx = np.minimum(np.arange(FRAMES + 1) * HOP_SAMPLES, SEGMENT_SAMPLES - 1)
    return {"x": segment[0, idx][None, :, None]}


@pytest.mark.parametrize("margin", [2.5, 1.0, 0.5, 0.0])
@pytest.mark.parametrize("n", [1000, SEGMENT_SAMPLES, 3 * SEGMENT_SAMPLES + 12345])
def test_stitched_frames_map_to_consecutive_audio(n, margin):
    audio = np.arange(1, n + 1, dtype=np.float32)  # sample i holds i + 1; padding holds 0
    out = run_segments(fake_forward, audio, margin)["x"][:, 0]
    centre = np.arange(len(out)) * HOP_SAMPLES
    # a frame centred at or past the last sample sees padding
    expected = np.where(centre < n, centre + 1, 0)
    assert len(out) >= n // HOP_SAMPLES
    assert np.array_equal(out, expected)


def test_margin_too_large():
    with pytest.raises(ValueError):
        run_segments(fake_forward, np.zeros(100, dtype=np.float32), margin=5.0)
