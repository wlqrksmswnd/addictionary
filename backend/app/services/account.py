"""사용자별 문장·기록·약점 음소."""

from __future__ import annotations

from collections import Counter, defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import ApiError
from app.db.models import Evaluation, Sentence, User
from app.schemas.account import WeakPhoneme
from app.services.errors import load_corrections
from app.services.g2p import tokenize


# ---------------------------------------------------------------------------
# 내 문장
# ---------------------------------------------------------------------------
def normalize_sentence(text: str, s: Settings) -> str:
    clean = " ".join((text or "").split())
    if not clean or not tokenize(clean):
        raise ApiError(400, "missing_text", "영어 문장(text)이 필요합니다.")
    if len(clean.split()) > s.MAX_SENTENCE_WORDS:
        raise ApiError(400, "text_too_long", f"문장은 최대 {s.MAX_SENTENCE_WORDS}단어까지 입력할 수 있습니다.")
    return clean


def list_sentences(user: User, db: Session) -> list[Sentence]:
    return list(db.scalars(select(Sentence).where(Sentence.user_id == user.id)
                           .order_by(Sentence.created_at.desc(), Sentence.id.desc())))


def add_sentence(user: User, text: str, db: Session, settings: Settings | None = None) -> tuple[Sentence, bool]:
    """(문장, 새로 만들었는지). 같은 문장이 이미 있으면 그것을 돌려준다 (목록이 중복되지 않게)."""
    clean = normalize_sentence(text, settings or get_settings())
    existing = db.scalars(select(Sentence).where(Sentence.user_id == user.id, Sentence.text == clean)).first()
    if existing:
        return existing, False
    sentence = Sentence(user_id=user.id, text=clean)
    db.add(sentence)
    db.commit()
    db.refresh(sentence)
    return sentence, True


def delete_sentence(user: User, sentence_id: int, db: Session) -> None:
    sentence = db.get(Sentence, sentence_id)
    if sentence is None or sentence.user_id != user.id:  # 남의 문장은 존재 여부도 알려주지 않는다
        raise ApiError(404, "not_found", "문장을 찾을 수 없습니다.")
    db.delete(sentence)
    db.commit()


# ---------------------------------------------------------------------------
# 회원 탈퇴
# ---------------------------------------------------------------------------
def delete_user(user: User, db: Session) -> None:
    """계정과 그 사용자의 문장·평가 기록을 모두 지운다 (되돌릴 수 없음).

    문장·평가는 User 관계의 cascade(delete-orphan)와 FK ondelete=CASCADE 로 함께 지워진다.
    발급한 토큰은 만료 전까지 서명상 유효하지만, 사용자가 없으므로 이후 요청은 401 이 된다.
    같은 구글 계정으로 다시 로그인하면 새 계정이 만들어진다 (is_new_user=true).
    """
    db.delete(user)
    db.commit()


# ---------------------------------------------------------------------------
# 기록 / 약점
# ---------------------------------------------------------------------------
def history(user: User, limit: int, db: Session) -> list[Evaluation]:
    return list(db.scalars(select(Evaluation).where(Evaluation.user_id == user.id)
                           .order_by(Evaluation.created_at.desc(), Evaluation.id.desc()).limit(limit)))


def weak_phonemes(user: User, limit: int, db: Session,
                  settings: Settings | None = None) -> tuple[list[WeakPhoneme], int]:
    """최근 WEAK_PHONEME_WINDOW 개 평가(ok)에서 음소별로 집계해 자주 틀리는 순으로 돌려준다.

    순위: 오류 횟수(치환·탈락) 많은 순 → 평균 GOP 낮은 순. WEAK_PHONEME_MIN_COUNT 번 미만 나온 음소는 뺀다.
    삽입(정답에 없는 모음)은 특정 정답 음소의 약점이 아니므로 집계하지 않는다.
    """
    s = settings or get_settings()
    rows = list(db.scalars(select(Evaluation.phoneme_results)
                           .where(Evaluation.user_id == user.id, Evaluation.status == "ok")
                           .order_by(Evaluation.created_at.desc(), Evaluation.id.desc()).limit(s.WEAK_PHONEME_WINDOW)))
    stats: dict[str, dict] = defaultdict(lambda: {"n": 0, "errors": 0, "gop": [], "score": [], "heard": Counter(),
                                                 "kinds": Counter()})
    for words in rows:
        for word in words or []:
            for p in word.get("phonemes", []):
                expected = p.get("expected")
                if not expected:
                    continue
                st = stats[expected]
                st["n"] += 1
                if p.get("gop") is not None:
                    st["gop"].append(float(p["gop"]))
                st["score"].append(float(p.get("score", 0)))
                if p.get("error_type") in ("substitution", "deletion"):
                    st["errors"] += 1
                    st["kinds"][p["error_type"]] += 1
                    if p["error_type"] == "substitution" and p.get("heard"):
                        st["heard"][p["heard"]] += 1

    corrections = load_corrections(s)
    out = []
    for ph, st in stats.items():
        if st["n"] < s.WEAK_PHONEME_MIN_COUNT:
            continue
        heard = st["heard"].most_common(1)[0][0] if st["heard"] else None
        tip = None
        if st["kinds"]:
            kind = st["kinds"].most_common(1)[0][0]
            tip = corrections.tip(kind, ph, heard if kind == "substitution" else None, word_final=True)
        out.append(WeakPhoneme(
            phoneme=ph, count=st["n"], error_count=st["errors"], error_rate=round(st["errors"] / st["n"], 3),
            mean_gop=round(sum(st["gop"]) / len(st["gop"]), 4) if st["gop"] else 0.0,
            mean_score=round(sum(st["score"]) / len(st["score"]), 1), common_heard=heard, tip=tip,
        ))
    out.sort(key=lambda w: (-w.error_count, w.mean_gop, w.phoneme))
    return out[:limit], len(rows)
