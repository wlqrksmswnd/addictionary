"""/evaluate 통합 테스트: 업로드 → 전처리 → G2P → mock 모델 → 정렬 → GOP → 오류 판별 → 억양 → 점수 → DB."""

from __future__ import annotations

import itertools
import logging

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import get_settings
from app.db.models import Evaluation
from app.db.session import get_sessionmaker
from app.schemas.error import ErrorResponse
from app.schemas.evaluate import EvaluateResponse
from tests.audio_utils import HAS_FFMPEG, encode, silence, voiced, write_wav
from tests.fakes import FAKE_KEY, TTS_HOST, tts_handler, wav_bytes
from tests.pitch_utils import rise_fall, voice

pytestmark = pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg/ffprobe not installed")

SR = 16_000


def _set(monkeypatch, **env):
    for k, v in env.items():
        monkeypatch.setenv(k, str(v))
    get_settings.cache_clear()


@pytest.fixture
def recording(tmp_path) -> bytes:
    """0.5초 무음 + 1.6초 발화 + 0.4초 무음 (16kHz WAV)."""
    x = np.concatenate([silence(0.5, SR), voiced(1.6, SR), silence(0.4, SR)])
    return write_wav(tmp_path / "rec.wav", x, SR).read_bytes()


@pytest.fixture
def ref_voice(tmp_path) -> bytes:
    """원어민 기준 음성 흉내: 억양 곡선이 있는 합성 음성."""
    return write_wav(tmp_path / "ref.wav", voice(rise_fall, 1.8), SR).read_bytes()


def post(client, audio: bytes, text: str, name="rec.wav", headers=None, **form):
    files = {"audio": (name, audio, "audio/wav")}
    if "reference_audio" in form:
        files["reference_audio"] = ("ref.wav", form.pop("reference_audio"), "audio/wav")
    return client.post("/evaluate", files=files, data={"text": text, **form}, headers=headers)


def ok_body(res) -> EvaluateResponse:
    assert res.status_code == 200, res.text
    return EvaluateResponse.model_validate(res.json())


def rows():
    with get_sessionmaker()() as s:
        return s.scalars(select(Evaluation).order_by(Evaluation.id)).all()


# ---------------------------------------------------------------------------
# 완료 기준
# ---------------------------------------------------------------------------
def test_full_response_from_real_pipeline(client, recording):
    body = ok_body(post(client, recording, "I think so."))
    assert body.status == "ok" and body.retry_reason is None
    assert body.meta.model_backend == "mock" and body.meta.latency_ms > 0
    assert body.sentence.text == "I think so." and body.sentence.score_source == "formula"
    assert body.sentence.score >= 90  # mock 이 문장을 정확히 들었다고 가정

    assert [w.word for w in body.words] == ["I", "think", "so"]
    phonemes = [p for w in body.words for p in w.phonemes]
    assert [p.expected for p in phonemes] == ["AY", "TH", "IH", "NG", "K", "S", "OW"]
    assert all(p.error_type is None and p.gop is not None for p in phonemes)
    # 음소 시각은 무음 제거 전 원본 녹음 기준 (앞쪽 0.5초 무음 - 패딩 0.1초 이후)
    assert phonemes[0].start_sec == pytest.approx(0.4, abs=0.1)
    assert all(a.end_sec <= b.start_sec for a, b in itertools.pairwise(phonemes))
    assert body.intonation is None  # 테스트에는 TTS 키가 없어 억양 생략 (발음 결과는 정상)


def test_different_sentence_is_retry(client, recording):
    body = ok_body(post(client, recording, "Walk down the street.", mock_transcript="Blue whales eat krill daily."))
    assert body.status == "retry" and body.retry_reason == "text_mismatch"
    assert body.sentence is None and body.words is None and body.intonation is None


def test_stage_timings_are_logged(client, recording, caplog):
    caplog.set_level(logging.INFO, logger="app.services.pipeline")
    body = ok_body(post(client, recording, "I think so."))
    line = next(r.getMessage() for r in caplog.records if r.getMessage().startswith("evaluate ok"))
    for stage in ("upload", "preprocess", "g2p", "features", "model", "alignment", "gop", "errors",
                  "assemble", "intonation", "calibrate", "save"):
        assert f" {stage}=" in line, (stage, line)
    total = float(line.split("total=")[1].split("ms")[0])
    assert total == pytest.approx(body.meta.latency_ms, abs=50)


# ---------------------------------------------------------------------------
# 오류 판별 / 억양 / 점수
# ---------------------------------------------------------------------------
def test_mock_substitution_reaches_response(client, recording):
    body = ok_body(post(client, recording, "I think so.", mock_substitutions="th:s"))
    th = body.words[1].phonemes[0]
    assert (th.expected, th.heard, th.error_type) == ("TH", "S", "substitution") and th.tip
    perfect = ok_body(post(client, recording, "I think so.")).sentence.score
    assert body.sentence.score < perfect - 10  # 한 음소 실수도 문장 점수에 반영 (평균 + 최솟값 가중치)


def test_tts_reference_intonation(client, recording, mock_http, monkeypatch):
    _set(monkeypatch, GOOGLE_TTS_API_KEY=FAKE_KEY)
    mock_http.route(TTS_HOST, tts_handler(audio=wav_bytes(samples=voice(rise_fall, 1.8))))
    body = ok_body(post(client, recording, "I think so."))
    assert body.intonation is not None
    assert body.intonation.reference == "tts" and body.intonation.counts_toward_total is False
    assert len(body.intonation.user_curve) == len(body.intonation.ref_curve) > 0
    # TTS 억양은 총점에 반영하지 않는다
    assert body.sentence.score == ok_body(post(client, recording, "I think so.")).sentence.score
    assert len(mock_http.calls_to(TTS_HOST)) == 1  # 두 번째 요청은 TTS 캐시


def test_native_reference_counts_toward_total(client, recording, ref_voice, monkeypatch):
    _set(monkeypatch, INTONATION_WEIGHT=0.5)
    body = ok_body(post(client, recording, "I think so.", reference_audio=ref_voice))
    it = body.intonation
    assert it.reference == "native" and it.counts_toward_total is True
    pron = ok_body(post(client, recording, "I think so.")).sentence.score  # 억양 없음 = 발음 점수
    assert body.sentence.score == pytest.approx(0.5 * pron + 0.5 * it.score, abs=0.1)


def test_intonation_failure_keeps_pronunciation_result(client, recording, ref_voice, monkeypatch, caplog):
    import app.services.pipeline as pipeline

    def boom(*a, **k):
        raise RuntimeError("pitch exploded")

    monkeypatch.setattr(pipeline, "evaluate_intonation", boom)
    caplog.set_level(logging.INFO)
    body = ok_body(post(client, recording, "I think so.", reference_audio=ref_voice))
    assert body.status == "ok" and body.words and body.intonation is None
    assert any("억양 계산 실패" in r.getMessage() and r.exc_info for r in caplog.records)


def test_unusable_reference_audio_only_drops_intonation(client, recording):
    body = ok_body(post(client, recording, "I think so.", reference_audio=b"not audio at all"))
    assert body.status == "ok" and body.intonation is None


def test_other_formats_work_end_to_end(client, tmp_path):
    x = np.concatenate([silence(0.4, 44_100), voiced(1.6, 44_100), silence(0.4, 44_100)])
    m4a = encode(write_wav(tmp_path / "r.wav", x, 44_100, channels=2), "m4a")
    assert ok_body(post(client, m4a.read_bytes(), "I think so.", name="rec.m4a")).status == "ok"


# ---------------------------------------------------------------------------
# 재녹음 (전처리 / 정렬 단계)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("make, reason", [
    (lambda p: write_wav(p, silence(2.0, SR), SR).read_bytes(), "no_speech"),
    (lambda p: b"definitely not audio", "unsupported_format"),
    (lambda p: write_wav(p, voiced(0.2, SR), SR).read_bytes(), "too_short"),
])
def test_preprocess_retry(client, tmp_path, make, reason):
    body = ok_body(post(client, make(tmp_path / "x.wav"), "I think so."))
    assert (body.status, body.retry_reason) == ("retry", reason)


def test_too_short_for_long_sentence(client, tmp_path):
    audio = write_wav(tmp_path / "s.wav", voiced(0.5, SR), SR).read_bytes()
    long_text = "Thank you very much for the wonderful coffee and the beautiful flowers yesterday."
    body = ok_body(post(client, audio, long_text))
    assert (body.status, body.retry_reason) == ("retry", "too_short")


# ---------------------------------------------------------------------------
# DB 저장
# ---------------------------------------------------------------------------
def test_results_are_saved_only_when_logged_in(client, recording, login):
    ok_body(post(client, recording, "I think so."))  # 로그인 없이 → 평가만, 저장 안 함
    assert rows() == []

    headers = login("alice")
    ok_body(post(client, recording, "I think so.", headers=headers, mock_substitutions="TH:S"))
    ok_body(post(client, recording, "Walk down the street.", headers=headers,
                 mock_transcript="Blue whales eat krill daily."))
    saved = rows()
    assert len(saved) == 2
    ok, retry = saved
    assert ok.user_id is not None and ok.user_id == retry.user_id
    assert ok.status == "ok" and ok.model_backend == "mock" and ok.retry_reason is None
    assert ok.score is not None and ok.text == "I think so."
    assert ok.phoneme_results[1]["phonemes"][0]["error_type"] == "substitution"
    assert ok.created_at is not None
    assert retry.status == "retry" and retry.retry_reason == "text_mismatch"
    assert retry.score is None and retry.phoneme_results is None
    with get_sessionmaker()() as sess:  # JSON 'null' 문자열이 아니라 SQL NULL 로 저장됐는지
        from sqlalchemy import text as sql

        assert sess.execute(sql("select count(*) from evaluations where phoneme_results is null")).scalar() == 1


def test_db_failure_does_not_break_response(client, recording, monkeypatch, caplog, login):
    from sqlalchemy.orm import Session

    headers = login("alice")  # 로그인해야 저장을 시도한다

    def broken_commit(self):
        raise RuntimeError("db down")

    monkeypatch.setattr(Session, "commit", broken_commit)
    caplog.set_level(logging.ERROR)
    assert ok_body(post(client, recording, "I think so.", headers=headers)).status == "ok"
    assert any("평가 기록 저장 실패" in r.getMessage() for r in caplog.records)


# ---------------------------------------------------------------------------
# 예외 → 스키마에 맞는 에러 + 로그
# ---------------------------------------------------------------------------
def _error(res, status, code):
    assert res.status_code == status, res.text
    assert ErrorResponse.model_validate(res.json()).code == code


@pytest.mark.parametrize("env, log_text", [
    ({"FFPROBE_PATH": "no-such-ffprobe"}, "오디오 전처리 불가"),
    ({"MODEL_BACKEND": "custom"}, "음소 모델을 사용할 수 없음"),  # 체크포인트 없음
    ({"CALIBRATOR_BACKEND": "model"}, "점수 보정 모델 미구현"),
])
def test_server_side_problems_are_503_and_logged(client, recording, monkeypatch, caplog, env, log_text):
    _set(monkeypatch, **env)
    caplog.set_level(logging.ERROR)
    _error(post(client, recording, "I think so."), 503, "service_unavailable")
    assert any(log_text in r.getMessage() for r in caplog.records)


def test_unexpected_error_is_500_and_logged(recording, monkeypatch, caplog):
    import app.services.pipeline as pipeline
    from app.db import models  # noqa: F401
    from app.db.base import Base
    from app.db.session import get_engine
    from app.main import create_app

    def boom(*a, **k):
        raise ZeroDivisionError("unexpected")

    monkeypatch.setattr(pipeline, "log_mel", boom)
    Base.metadata.create_all(get_engine())
    caplog.set_level(logging.ERROR)
    with TestClient(create_app(), raise_server_exceptions=False) as c:
        res = post(c, recording, "I think so.")
    _error(res, 500, "internal_error")
    assert "unexpected" not in res.text  # 내부 원인은 응답에 노출하지 않고
    assert any(r.exc_info and r.exc_info[0] is ZeroDivisionError for r in caplog.records)  # 로그에 남긴다


@pytest.mark.parametrize("form, code", [
    ({"mock_substitutions": "TH-S"}, "invalid_request"),
    ({"mock_substitutions": "TH:XX"}, "invalid_request"),
])
def test_bad_dev_inputs(client, recording, form, code):
    _error(post(client, recording, "I think so.", **form), 400, code)


def test_text_without_words(client, recording):
    _error(post(client, recording, "?! ..."), 400, "missing_text")


def test_calibration_model_source_flows_to_response(client, recording, monkeypatch):
    """학습된 보정 모델이 같은 인터페이스로 들어오면 score_source 가 calibration_model 이 된다."""
    import app.services.pipeline as pipeline
    from app.models.base import ScoreCalibrator

    class TrainedCalibrator(ScoreCalibrator):
        def predict(self, features):
            return {"sentence_score": 42.0, "score_source": "calibration_model"}

    monkeypatch.setattr(pipeline, "get_calibrator", lambda: TrainedCalibrator())
    body = ok_body(post(client, recording, "I think so."))
    assert body.sentence.score == 42.0 and body.sentence.score_source == "calibration_model"


def test_stage_timings_reach_real_server_log(monkeypatch):
    """uvicorn 처럼 루트 로거에 핸들러가 없는 환경에서도 app 로그가 출력되는지."""
    import io
    import logging as lg

    from app.core.logging import configure_logging

    root, app_logger = lg.getLogger(), lg.getLogger("app")
    monkeypatch.setattr(root, "handlers", [])
    monkeypatch.setattr(app_logger, "handlers", [])
    configure_logging("INFO")
    handler = app_logger.handlers[0]
    buf = io.StringIO()
    monkeypatch.setattr(handler, "stream", buf)
    lg.getLogger("app.services.pipeline").info("evaluate ok | total=1ms")
    lg.getLogger("app.services.tts").info("POST https://x/v1/text:synthesize?key=SECRET")
    out = buf.getvalue()
    assert "evaluate ok | total=1ms" in out
    assert "key=***" in out and "SECRET" not in out  # 하위 로거(app.services.*) 기록도 키를 가린다
    configure_logging("INFO")
    assert len(app_logger.handlers) == 1  # 여러 번 불러도 핸들러 하나


# ---------------------------------------------------------------------------
# 개발용 입력: mock 이 아니면 무시, 앱 팀 문서에는 숨김
# ---------------------------------------------------------------------------
@pytest.fixture
def real_model_mode(monkeypatch):
    """MODEL_BACKEND=custom 인 실제 모델 상황 흉내: 문장을 정확히 읽은 출력을 내는 모델. 개발용 kwargs 가 오면 실패."""
    import app.services.pipeline as pipeline
    from app.models.mock import MockPhonemeModel
    from app.services.g2p import sentence_to_phonemes

    _set(monkeypatch, MODEL_BACKEND="custom")

    def factory(**kwargs):
        assert kwargs == {}, f"실제 모델에 개발용 입력이 전달됨: {kwargs}"
        return MockPhonemeModel(sentence_to_phonemes("I think so.").phonemes)

    monkeypatch.setattr(pipeline, "get_phoneme_model", factory)


@pytest.mark.parametrize("form", [
    {"mock_transcript": "Blue whales eat krill daily."},  # mock 이면 retry 가 나올 입력
    {"mock_substitutions": "TH:S"},  # mock 이면 치환이 나올 입력
    {"mock_substitutions": "this is not valid"},  # mock 이면 400 이 나올 입력
])
def test_dev_inputs_are_ignored_when_not_mock(client, recording, real_model_mode, caplog, form):
    caplog.set_level(logging.WARNING)
    body = ok_body(post(client, recording, "I think so.", **form))
    assert body.status == "ok" and body.meta.model_backend == "custom"
    assert all(p.error_type is None for w in body.words for p in w.phonemes)
    assert any("개발용 입력" in r.getMessage() and "무시" in r.getMessage() for r in caplog.records)


def test_dev_inputs_apply_only_in_mock(client, recording):
    assert ok_body(post(client, recording, "I think so.",
                        mock_transcript="Blue whales eat krill daily.")).status == "retry"


def test_dev_inputs_hidden_from_openapi(client):
    spec = client.get("/openapi.json").json()
    body_schema = next(v for k, v in spec["components"]["schemas"].items() if k.startswith("Body_evaluate"))
    assert {"audio", "text", "reference_audio"} <= set(body_schema["properties"])
    assert "mock_transcript" not in body_schema["properties"]
    assert "mock_substitutions" not in body_schema["properties"]
    assert "mock_" not in str(spec["paths"]["/evaluate"])


def test_dev_inputs_not_in_app_team_doc():
    from pathlib import Path

    doc = (Path(__file__).resolve().parents[1] / "docs" / "api_schema.md").read_text(encoding="utf-8")
    assert "mock_transcript" not in doc and "mock_substitutions" not in doc


# ---------------------------------------------------------------------------
# 삽입 감점이 문장 점수에도 반영
# ---------------------------------------------------------------------------
def test_insertion_in_every_word_keeps_sentence_below_100(client, recording):
    body = ok_body(post(client, recording, "Sit down.", mock_transcript="Sit uh down uh"))
    assert all(any(p.error_type == "insertion" for p in w.phonemes) for w in body.words)  # 모든 단어에 삽입
    assert all(p.score == 100 for w in body.words for p in w.phonemes if p.error_type != "insertion")
    assert body.sentence.score < 100
    # 단어 점수 평균과 같음
    assert body.sentence.score == pytest.approx(sum(w.score for w in body.words) / len(body.words))
