from app.core import constants as c


def test_phoneme_set():
    assert c.NUM_PHONEMES == 40
    assert c.PHONEMES[c.BLANK_INDEX] == c.BLANK_TOKEN
    assert len(c.ARPABET_PHONEMES) == 39
    assert len(set(c.PHONEMES)) == 40
    assert c.PHONEMES[1] == "AA" and c.PHONEMES[39] == "ZH"
    assert c.PHONEME_TO_INDEX["R"] == 28


def test_audio_mel_conventions():
    assert c.SAMPLE_RATE == 16000
    assert (c.WIN_LENGTH, c.HOP_LENGTH, c.N_MELS) == (400, 160, 80)
    assert abs(c.MODEL_FRAME_SEC - 0.02) < 1e-12
    assert c.model_output_length(101) == 50
