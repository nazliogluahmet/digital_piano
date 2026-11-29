import numpy as np
import pytest
import soundfile as sf

from pianoviz.audio import load_audio


def test_decode_and_resample(tmp_path):
    path = tmp_path / "tone.wav"
    t = np.arange(44100) / 44100
    sf.write(path, 0.5 * np.sin(2 * np.pi * 440 * t), 44100)
    mono = load_audio(path, sr=16000)
    assert mono.dtype == np.float32
    assert abs(len(mono) - 16000) <= 16
    assert load_audio(path, sr=16000, mono=False).shape[1] == 2


def test_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_audio(tmp_path / "nope.mp3", sr=16000)
