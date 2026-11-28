"""로그인(/auth/login)과 사용자별 API(/me/*)."""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.core.config import get_settings
from app.core.errors import ApiError
from app.db.session import get_db
from app.schemas.account import (
    HistoryItem,
    HistoryOut,
    LoginRequest,
    LoginResponse,
    SentenceIn,
    SentenceList,
    SentenceOut,
    UserOut,
    WeakPhonemesOut,
)
from app.schemas.error import ErrorResponse
from app.services import account
from app.services.auth import AuthNotConfigured, ProviderVerifier, get_verifier, login

router = APIRouter()
logger = logging.getLogger(__name__)
DB = Annotated[Session, Depends(get_db)]


def _err(*codes: int) -> dict:
    return {c: {"model": ErrorResponse} for c in codes}


def provider_verifier(body: LoginRequest) -> ProviderVerifier:
    """제공자 검증기 의존성 (테스트에서 app.dependency_overrides 로 가짜 검증기를 넣는다)."""
    try:
        return get_verifier(body.provider)
    except AuthNotConfigured as e:
        logger.error("로그인 설정 없음: %s", e)
        raise ApiError(503, "auth_not_configured", "로그인 기능이 서버에 설정되지 않았습니다.") from e


@router.post("/auth/login", response_model=LoginResponse, responses=_err(400, 401, 503), tags=["auth"],
             summary="소셜 로그인 → 자체 토큰 발급")
def auth_login(body: LoginRequest, db: DB,
               verifier: Annotated[ProviderVerifier, Depends(provider_verifier)]) -> LoginResponse:
    token_type = "id_token" if body.id_token else "access_token"
    user, token, expires_in, created = login(body.id_token or body.access_token, token_type, verifier, db)
    return LoginResponse(access_token=token, expires_in=expires_in, is_new_user=created,
                         user=UserOut(id=user.id, nickname=user.nickname, email=user.email, provider=user.provider))


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT, responses=_err(401), tags=["me"],
               summary="회원 탈퇴 (계정·문장·평가 기록 삭제)")
def delete_me(user: CurrentUser, db: DB) -> Response:
    user_id = user.id
    account.delete_user(user, db)
    logger.info("회원 탈퇴: user_id=%s", user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me/sentences", response_model=SentenceList, responses=_err(401), tags=["me"], summary="내가 추가한 문장")
def my_sentences(user: CurrentUser, db: DB) -> SentenceList:
    return SentenceList(sentences=[SentenceOut(id=x.id, text=x.text, created_at=x.created_at)
                                   for x in account.list_sentences(user, db)])


@router.post("/me/sentences", response_model=SentenceOut, status_code=status.HTTP_201_CREATED,
             responses={200: {"model": SentenceOut, "description": "같은 문장이 이미 있음 (기존 것을 돌려줌)"},
                        **_err(400, 401)}, tags=["me"], summary="문장 추가")
def add_my_sentence(body: SentenceIn, user: CurrentUser, db: DB, response: Response) -> SentenceOut:
    sentence, created = account.add_sentence(user, body.text, db)
    if not created:
        response.status_code = status.HTTP_200_OK
    return SentenceOut(id=sentence.id, text=sentence.text, created_at=sentence.created_at)


@router.delete("/me/sentences/{sentence_id}", status_code=status.HTTP_204_NO_CONTENT, responses=_err(401, 404),
               tags=["me"], summary="문장 삭제")
def delete_my_sentence(sentence_id: int, user: CurrentUser, db: DB) -> Response:
    account.delete_sentence(user, sentence_id, db)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me/history", response_model=HistoryOut, responses=_err(401), tags=["me"],
            summary="내 평가 기록 (최근 N개)")
def my_history(user: CurrentUser, db: DB, limit: Annotated[int | None, Query(ge=1)] = None) -> HistoryOut:
    s = get_settings()
    n = min(limit or s.HISTORY_DEFAULT_LIMIT, s.HISTORY_MAX_LIMIT)
    items = [HistoryItem(id=e.id, text=e.text, status=e.status, retry_reason=e.retry_reason, score=e.score,
                         intonation_score=e.intonation_score, model_backend=e.model_backend, created_at=e.created_at)
             for e in account.history(user, n, db)]
    return HistoryOut(items=items, limit=n)


@router.get("/me/weak-phonemes", response_model=WeakPhonemesOut, responses=_err(401), tags=["me"],
            summary="자주 틀리는 소리 상위 N개")
def my_weak_phonemes(user: CurrentUser, db: DB, limit: Annotated[int, Query(ge=1, le=39)] = 5) -> WeakPhonemesOut:
    phonemes, used = account.weak_phonemes(user, limit, db)
    return WeakPhonemesOut(phonemes=phonemes, evaluations_used=used)
