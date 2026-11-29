"""/evaluate 평가 파이프라인.

전처리 → G2P → 로그 멜 → 모델 추론 → 강제 정렬 → GOP → 오류 판별 → 억양 비교 → 점수 보정 → 응답 조립 → DB 저장

- 모델은 MODEL_BACKEND 에 따라 고른다. mock 은 소리를 알아듣지 못하므로 '들었다고 가정할' 내용을 생성 시점에
  받는다: 기본은 목표 문장 그대로(정확히 읽음), 개발용 입력 mock_transcript / mock_substitutions 로 바꿀 수 있다.
- 억양: reference_audio 가 있으면 reference='native', 없으면 같은 문장의 TTS 음성으로 reference='tts'.
  억양 계산이 어떤 이유로든 실패하면 발음 결과는 그대로 돌려주고 intonation 만 null (원인은 로그).
- 재녹음(retry)이면 억양·점수 계산을 건너뛴다 (스키마상 sentence/words/intonation 이 null).
- 서버 쪽 의존성 문제(ffmpeg 없음, NLTK 데이터 없음, 모델·보정기 미구현)는 503 service_unavailable.
- DB 저장: 로그인한 경우에만(user_id). 저장 실패는 응답을 막지 않는다 (로그만).
- 단계별 시간은 로그 한 줄로 남기고, 전체 시간은 meta.latency_ms.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.constants import model_output_length
from app.core.errors import ApiError
from app.core.timing import StageTimer
from app.db.models import Evaluation
from app.models.factory import get_calibrator, get_phoneme_model
from app.models.validation import ModelContractError, ModelLoadError
from app.schemas.evaluate import EvaluateResponse, IntonationResult, RetryReason, WordResult
from app.services.audio import AudioProcessingError, AudioResult, preprocess_audio
from app.services.features import log_mel
from app.services.g2p import G2PResourceError, G2PResult, sentence_to_phonemes
from app.services.intonation import evaluate_intonation
from app.services.reference_audio import tts_reference
from app.services.scoring import evaluate_phonemes

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EvaluateInput:
    audio_path: Path
    text: str
    work_dir: Path
    reference_path: Path | None = None  # 원어민 기준 음성 (선택)
    mock_transcript: str | None = None  # [개발용] mock 이 들었다고 가정할 문장
    mock_substitutions: dict[str, str] | None = None  # [개발용] mock 오류 주입 {정답: 들린}


def parse_mock_substitutions(raw: str | None) -> dict[str, str] | None:
    """'TH:S, R:L' → {'TH': 'S', 'R': 'L'}."""
    if raw is None or not raw.strip():
        return None
    out = {}
    for pair in raw.split(","):
        expected, sep, heard = pair.strip().upper().partition(":")
        if not sep or not expected or not heard:
            raise ApiError(400, "invalid_request", "mock_substitutions 형식은 'TH:S,R:L' 입니다.")
        out[expected.strip()] = heard.strip()
    return out


# ---------------------------------------------------------------------------
# 단계
# ---------------------------------------------------------------------------
def preprocess(path: Path, work_dir: Path, s: Settings) -> AudioResult:
    """전처리. 서버 쪽 문제(ffmpeg 없음 등)는 503, 녹음 문제는 AudioResult.retry_reason.

    /evaluate 와 /game/speak 가 함께 쓴다.
    """
    try:
        return preprocess_audio(path, work_dir, s)
    except AudioProcessingError as e:
        logger.error("오디오 전처리 불가 (서버 설정): %s", e)
        raise ApiError(503, "service_unavailable",
                       "음성 처리 기능을 사용할 수 없습니다. 관리자에게 문의해 주세요.") from e


def _g2p(text: str) -> G2PResult:
    try:
        g2p = sentence_to_phonemes(text)
    except G2PResourceError as e:
        logger.error("G2P 불가 (NLTK 데이터): %s", e)
        raise ApiError(503, "service_unavailable", "발음 사전을 불러올 수 없습니다. 관리자에게 문의해 주세요.") from e
    if not g2p.phonemes:
        raise ApiError(400, "missing_text", "평가할 영어 단어가 없습니다. 문장(text)을 확인해 주세요.")
    return g2p


def load_phoneme_model(expected: list[str], s: Settings, mock_transcript: str | None = None,
                       mock_substitutions: dict[str, str] | None = None):
    """설정의 음소 모델. mock 이면 '들었다고 가정할' 음소열을 넣어 만든다: 기본은 expected(정확히 읽음),
    mock_transcript 가 있으면 그 문장의 음소열. 모델 미준비는 503 (/evaluate, /game/speak 공용)."""
    kwargs = {}
    if s.MODEL_BACKEND == "mock":
        heard = sentence_to_phonemes(mock_transcript).phonemes if mock_transcript else expected
        kwargs = {"phonemes": heard or expected, "substitutions": _valid_subs(mock_substitutions, heard)}
    try:
        return get_phoneme_model(**kwargs)
    except (ModelLoadError, NotImplementedError) as e:
        logger.error("음소 모델을 사용할 수 없음 (MODEL_BACKEND=%s): %s", s.MODEL_BACKEND, e)
        raise ApiError(503, "service_unavailable", "발음 평가 모델이 준비되지 않았습니다.") from e
    except ValueError as e:  # mock 오류 주입 값이 잘못됨
        raise ApiError(400, "invalid_request", f"mock 입력이 올바르지 않습니다: {e}") from e


def infer_log_probs(model, mel, audio: AudioResult):
    """멜 규약 모델은 predict(mel), 파형이 필요한 모델(public)은 predict_waveform. 출력 규약 위반은 503."""
    try:
        if getattr(model, "requires_waveform", False):
            return model.predict_waveform(audio.waveform, num_frames=model_output_length(mel.shape[0]))
        return model.predict(mel)
    except ModelContractError as e:
        logger.error("모델 출력이 규약과 다름: %s", e)
        raise ApiError(503, "service_unavailable", "발음 평가 모델이 올바르게 동작하지 않습니다.") from e


def _valid_subs(subs: dict[str, str] | None, heard: list[str]) -> dict[str, str] | None:
    """mock 이 들은 음소열에 없는 음소의 치환은 무시한다 (예: 'TH:S' 인데 문장에 TH 가 없음)."""
    if not subs:
        return None
    return {k: v for k, v in subs.items() if k in heard} or None


def _intonation(audio: AudioResult, inp: EvaluateInput, db: Session, s: Settings) -> IntonationResult | None:
    """실패해도 예외를 밖으로 내지 않는다 → None."""
    try:
        if inp.reference_path is not None:
            ref_dir = inp.work_dir / "reference_work"
            ref_dir.mkdir(exist_ok=True)
            ref = preprocess_audio(inp.reference_path, ref_dir, s)
            if not ref.ok:
                logger.info("억양 생략: 기준 음성 사용 불가 (%s)", ref.retry_reason)
                return None
            ref_wave, reference = ref.waveform, "native"
        else:
            _, ref_wave = tts_reference(inp.text, db, settings=s)
            reference = "tts"
        outcome = evaluate_intonation(np.asarray(audio.waveform), ref_wave, reference, s)
        if not outcome.ok:
            logger.info("억양 생략: %s 곡선 %s", outcome.source, outcome.reason)
        return outcome.result
    except ApiError as e:  # TTS 미설정·한도·실패 등
        logger.info("억양 생략: 기준 음성 TTS 불가 (%s)", e.code)
    except Exception:
        logger.exception("억양 계산 실패")
    return None


def _calibrate(words: list[WordResult], intonation: IntonationResult | None) -> dict:
    try:
        calibrator = get_calibrator()
    except NotImplementedError as e:
        logger.error("점수 보정 모델 미구현: CALIBRATOR_BACKEND=%s", get_settings().CALIBRATOR_BACKEND)
        raise ApiError(503, "service_unavailable", "점수 보정 모델이 준비되지 않았습니다.") from e
    phonemes = [p for w in words for p in w.phonemes]
    phoneme_scores = [p.score for p in phonemes if p.error_type != "insertion"]
    return calibrator.predict({
        "phoneme_scores": phoneme_scores,
        "insertion_count": len(phonemes) - len(phoneme_scores),
        "word_count": len(words),
        "word_scores": [w.score for w in words],
        "intonation_score": intonation.score if intonation else None,
        "intonation_counts_toward_total": bool(intonation and intonation.counts_toward_total),
    })


def _save(db: Session, text: str, resp: EvaluateResponse, user_id: int | None) -> None:
    """로그인한 경우에만 기록을 남긴다."""
    if user_id is None:
        return
    try:
        db.add(Evaluation(
            user_id=user_id,
            text=text,
            status=resp.status,
            retry_reason=resp.retry_reason,
            score=resp.sentence.score if resp.sentence else None,
            intonation_score=resp.intonation.score if resp.intonation else None,
            phoneme_results=[w.model_dump() for w in resp.words] if resp.words else None,
            model_backend=resp.meta.model_backend,
        ))
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("평가 기록 저장 실패")


# ---------------------------------------------------------------------------
# 전체
# ---------------------------------------------------------------------------
def run_evaluation(inp: EvaluateInput, db: Session, timer: StageTimer | None = None,
                   settings: Settings | None = None, user_id: int | None = None) -> EvaluateResponse:
    """user_id: 로그인한 사용자. None(비로그인)이면 평가는 하지만 기록은 저장하지 않는다."""
    s = settings or get_settings()
    timer = timer or StageTimer()
    text = " ".join(inp.text.split())

    def respond(status: str, reason: RetryReason | None = None, sentence=None, words=None,
                intonation=None) -> EvaluateResponse:
        resp = EvaluateResponse.model_validate({
            "status": status, "retry_reason": reason, "sentence": sentence, "words": words,
            "intonation": intonation,
            "meta": {"model_backend": s.MODEL_BACKEND, "latency_ms": 0.0},
        })
        with timer.stage("save"):
            _save(db, text, resp, user_id)
        resp.meta.latency_ms = round(timer.total_ms(), 1)
        logger.info("evaluate %s%s | %s", status, f"({reason})" if reason else "", timer.summary())
        return resp

    with timer.stage("preprocess"):
        audio = preprocess(inp.audio_path, inp.work_dir, s)
    if not audio.ok:
        return respond("retry", audio.retry_reason)

    with timer.stage("g2p"):
        g2p = _g2p(text)
    with timer.stage("features"):
        mel = log_mel(audio.waveform, settings=s)
    with timer.stage("model"):
        model = load_phoneme_model(g2p.phonemes, s, inp.mock_transcript, inp.mock_substitutions)
        log_probs = infer_log_probs(model, mel, audio)

    result = evaluate_phonemes(log_probs, g2p, speech_sec=audio.speech_sec,
                               time_offset_sec=audio.trim_start_sec, settings=s, timer=timer)
    if result.status == "retry":
        return respond("retry", result.retry_reason)

    with timer.stage("intonation"):
        intonation = _intonation(audio, inp, db, s)
    with timer.stage("calibrate"):
        scores = _calibrate(result.words, intonation)

    return respond(
        "ok",
        sentence={"text": text, "score": scores["sentence_score"], "score_source": scores["score_source"]},
        words=[w.model_dump() for w in result.words],
        intonation=intonation.model_dump() if intonation else None,
    )
