"""로그인(/auth/login), 자체 JWT, 인증 의존성, 사용자별 API(/me/*)."""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

import httpx
import jwt
import numpy as np
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.core.config import get_settings
from app.schemas.account import HistoryOut, LoginResponse, SentenceList, SentenceOut, WeakPhonemesOut
from app.schemas.error import ErrorResponse
from app.services.auth import JWT_AUDIENCE, JWT_ISSUER, GoogleVerifier, ProviderTokenError
from tests.audio_utils import HAS_FFMPEG, silence, voiced, write_wav

CLIENT_ID = "test-client.apps.googleusercontent.com"
SECRET = "test-jwt-secret-that-is-at-least-32-characters"


def _set(monkeypatch, **env):
    for k, v in env.items():
        monkeypatch.setenv(k, str(v))
    get_settings.cache_clear()


def _error(res, status, code):
    assert res.status_code == status, res.text
    assert ErrorResponse.model_validate(res.json()).code == code
    return res


# ---------------------------------------------------------------------------
# 완료 기준: 가짜 검증기로 로그인 → JWT → 인증이 필요한 API
# ---------------------------------------------------------------------------
def test_login_issues_jwt_and_protected_api_works(client, login):
    from app.api.account import provider_verifier
    from tests.conftest import FakeVerifier

    client.app.dependency_overrides[provider_verifier] = lambda: FakeVerifier()
    res = client.post("/auth/login", json={"provider": "google", "id_token": "good-alice"})
    body = LoginResponse.model_validate(res.json())
    assert body.token_type == "bearer" and body.is_new_user is True
    assert body.user.nickname == "Alice" and body.user.email == "alice@example.com" and body.user.provider == "google"
    assert body.expires_in == get_settings().JWT_EXPIRE_MINUTES * 60

    claims = jwt.decode(body.access_token, SECRET, algorithms=["HS256"], audience=JWT_AUDIENCE, issuer=JWT_ISSUER)
    assert claims["sub"] == str(body.user.id)

    headers = {"Authorization": f"Bearer {body.access_token}"}
    assert client.get("/me/sentences", headers=headers).json() == {"sentences": []}


def test_same_provider_user_logs_in_to_same_account(client, login):
    from app.api.account import provider_verifier
    from tests.conftest import FakeVerifier

    client.app.dependency_overrides[provider_verifier] = lambda: FakeVerifier()
    first = client.post("/auth/login", json={"provider": "google", "id_token": "good-alice"}).json()
    again = client.post("/auth/login", json={"provider": "google", "access_token": "good-alice"}).json()
    other = client.post("/auth/login", json={"provider": "google", "id_token": "good-bob"}).json()
    assert first["user"]["id"] == again["user"]["id"] and again["is_new_user"] is False
    assert other["user"]["id"] != first["user"]["id"]


# ---------------------------------------------------------------------------
# 완료 기준: 토큰이 없거나 잘못되면 401
# ---------------------------------------------------------------------------
PROTECTED = [("get", "/me/sentences"), ("post", "/me/sentences"), ("delete", "/me/sentences/1"),
             ("get", "/me/history"), ("get", "/me/weak-phonemes"), ("delete", "/me")]


def _call(client, method, path, headers=None):
    kw = {"headers": headers}
    if method == "post":
        kw["json"] = {"text": "Hello there."}
    return getattr(client, method)(path, **kw)


@pytest.mark.parametrize("method, path", PROTECTED)
def test_missing_token_is_401(client, method, path):
    res = _error(_call(client, method, path), 401, "unauthorized")
    assert res.headers["www-authenticate"] == "Bearer"


def _token(sub="1", secret=SECRET, exp_minutes=60, **extra):
    now = datetime.now(timezone.utc)
    claims = {"sub": sub, "iss": JWT_ISSUER, "aud": JWT_AUDIENCE, "iat": now,
              "exp": now + timedelta(minutes=exp_minutes), **extra}
    return jwt.encode(claims, secret, algorithm="HS256")


@pytest.mark.parametrize("header", [
    "Bearer not-a-jwt",
    "Bearer " + _token(secret="another-secret-also-at-least-32-characters!!"),  # 서명 키가 다름
    "Bearer " + _token(exp_minutes=-5),  # 만료
    "Bearer " + _token(iss="someone-else"),  # 다른 발급자
    "Bearer " + _token(aud="other-app"),  # 다른 대상
    "Bearer " + _token(sub="abc"),  # sub 가 사용자 ID 가 아님
    "Basic dXNlcjpwYXNz",  # Bearer 가 아님
    "Bearer",  # 토큰 없음
])
def test_bad_token_is_401(client, header):
    _error(client.get("/me/sentences", headers={"Authorization": header}), 401, "unauthorized")


def test_expired_token_message(client):
    res = client.get("/me/history", headers={"Authorization": f"Bearer {_token(exp_minutes=-1)}"})
    assert "만료" in _error(res, 401, "unauthorized").json()["message"]


def test_token_for_deleted_user_is_401(client, login):
    headers = login("alice")
    from app.db.models import User
    from app.db.session import get_sessionmaker

    with get_sessionmaker()() as s:
        for u in s.query(User).all():
            s.delete(u)
        s.commit()
    _error(client.get("/me/sentences", headers=headers), 401, "unauthorized")


def test_provider_token_rejected_is_401(client, login):
    login("alice")  # 가짜 검증기 장착
    res = client.post("/auth/login", json={"provider": "google", "id_token": "forged"})
    _error(res, 401, "login_failed")


@pytest.mark.parametrize("payload", [
    {"provider": "google"},  # 토큰 없음
    {"provider": "google", "id_token": "good-a", "access_token": "good-a"},  # 둘 다
    {"provider": "kakao", "id_token": "x"},  # 이번 범위 밖
])
def test_bad_login_request_is_400(client, login, payload):
    login("alice")
    _error(client.post("/auth/login", json=payload), 400, "invalid_request")


def test_missing_jwt_secret_is_503(client, login, monkeypatch):
    login("alice")
    _set(monkeypatch, JWT_SECRET="")
    _error(client.post("/auth/login", json={"provider": "google", "id_token": "good-alice"}), 503,
           "auth_not_configured")
    _error(client.get("/me/sentences", headers={"Authorization": f"Bearer {_token()}"}), 503, "auth_not_configured")


def test_short_jwt_secret_is_rejected(client, login, monkeypatch):
    login("alice")
    _set(monkeypatch, JWT_SECRET="too-short")
    _error(client.post("/auth/login", json={"provider": "google", "id_token": "good-alice"}), 503,
           "auth_not_configured")


def test_missing_google_client_ids_is_503(client, monkeypatch):
    _set(monkeypatch, GOOGLE_CLIENT_IDS="[]")
    _error(client.post("/auth/login", json={"provider": "google", "id_token": "x"}), 503, "auth_not_configured")


# ---------------------------------------------------------------------------
# /me/sentences
# ---------------------------------------------------------------------------
def test_sentences_crud_and_isolation(client, login):
    alice, bob = login("alice"), login("bob")
    res = client.post("/me/sentences", json={"text": "  I   really like it. "}, headers=alice)
    assert res.status_code == 201
    created = SentenceOut.model_validate(res.json())
    assert created.text == "I really like it."

    dup = client.post("/me/sentences", json={"text": "I really like it."}, headers=alice)
    assert dup.status_code == 200 and dup.json()["id"] == created.id  # 중복은 기존 것을 돌려줌

    client.post("/me/sentences", json={"text": "Thank you very much."}, headers=alice)
    mine = SentenceList.model_validate(client.get("/me/sentences", headers=alice).json()).sentences
    assert [s.text for s in mine] == ["Thank you very much.", "I really like it."]  # 최신순
    assert client.get("/me/sentences", headers=bob).json() == {"sentences": []}  # 남의 문장은 안 보임

    _error(client.delete(f"/me/sentences/{created.id}", headers=bob), 404, "not_found")  # 남의 문장 삭제 불가
    assert client.delete(f"/me/sentences/{created.id}", headers=alice).status_code == 204
    assert len(client.get("/me/sentences", headers=alice).json()["sentences"]) == 1
    _error(client.delete(f"/me/sentences/{created.id}", headers=alice), 404, "not_found")


@pytest.mark.parametrize("text, code", [("", "missing_text"), ("?!", "missing_text"),
                                        (" ".join(["word"] * 21), "text_too_long")])
def test_sentence_validation(client, login, text, code):
    _error(client.post("/me/sentences", json={"text": text}, headers=login()), 400, code)


# ---------------------------------------------------------------------------
# /evaluate 연동: 로그인했을 때만 기록 → /me/history, /me/weak-phonemes
# ---------------------------------------------------------------------------
# 회원 탈퇴 DELETE /me
# ---------------------------------------------------------------------------
def _add_evaluation(user_id: int, sentence_id: int | None = None) -> None:
    from app.db.models import Evaluation
    from app.db.session import get_sessionmaker

    with get_sessionmaker()() as s:
        s.add(Evaluation(user_id=user_id, sentence_id=sentence_id, text="I think so.", status="ok", score=80.0,
                         phoneme_results=[], model_backend="mock"))
        s.commit()


def _counts(user_id: int) -> tuple[int, int, int]:
    from app.db.models import Evaluation, Sentence, User
    from app.db.session import get_sessionmaker

    with get_sessionmaker()() as s:
        return (s.query(User).filter_by(id=user_id).count(), s.query(Sentence).filter_by(user_id=user_id).count(),
                s.query(Evaluation).filter_by(user_id=user_id).count())


def _user_id(client, headers) -> int:
    token = headers["Authorization"].split()[1]
    return int(jwt.decode(token, SECRET, algorithms=["HS256"], audience=JWT_AUDIENCE, issuer=JWT_ISSUER)["sub"])


def test_delete_me_removes_account_and_data_only_for_that_user(client, login):
    alice, bob = login("alice"), login("bob")
    alice_id, bob_id = _user_id(client, alice), _user_id(client, bob)
    sid = client.post("/me/sentences", json={"text": "Thank you very much."}, headers=alice).json()["id"]
    client.post("/me/sentences", json={"text": "I really like it."}, headers=alice)
    client.post("/me/sentences", json={"text": "See you later."}, headers=bob)
    _add_evaluation(alice_id, sid)
    _add_evaluation(alice_id)
    _add_evaluation(bob_id)
    assert _counts(alice_id) == (1, 2, 2)

    res = client.delete("/me", headers=alice)
    assert res.status_code == 204 and res.content == b""
    assert _counts(alice_id) == (0, 0, 0)  # 계정·문장·평가 기록 모두 삭제
    assert _counts(bob_id) == (1, 1, 1)  # 다른 사용자는 그대로
    assert len(client.get("/me/history", headers=bob).json()["items"]) == 1


def test_token_after_delete_me_is_401_and_relogin_creates_new_account(client, login):
    alice = login("alice")
    old_id = _user_id(client, alice)
    client.post("/me/sentences", json={"text": "Thank you very much."}, headers=alice)
    assert client.delete("/me", headers=alice).status_code == 204

    res = _error(client.get("/me/sentences", headers=alice), 401, "unauthorized")  # 지운 계정의 토큰
    assert res.headers["www-authenticate"] == "Bearer"
    _error(client.delete("/me", headers=alice), 401, "unauthorized")  # 두 번 탈퇴 불가

    again = client.post("/auth/login", json={"provider": "google", "id_token": "good-alice"}).json()
    assert again["is_new_user"] is True and again["user"]["id"] != old_id  # 탈퇴한 ID 는 재사용하지 않음
    _error(client.get("/me/sentences", headers=alice), 401, "unauthorized")  # 다시 가입해도 예전 토큰은 안 통함
    headers = {"Authorization": f"Bearer {again['access_token']}"}
    assert client.get("/me/sentences", headers=headers).json() == {"sentences": []}  # 이전 기록 없음
    assert client.get("/me/history", headers=headers).json()["items"] == []


# ---------------------------------------------------------------------------
@pytest.fixture
def recording(tmp_path) -> bytes:
    x = np.concatenate([silence(0.5, 16000), voiced(1.6, 16000), silence(0.4, 16000)])
    return write_wav(tmp_path / "rec.wav", x, 16000).read_bytes()


def _evaluate(client, wav, text, headers=None, **form):
    return client.post("/evaluate", files={"audio": ("r.wav", wav)}, data={"text": text, **form}, headers=headers)


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg/ffprobe not installed")
def test_history_and_weak_phonemes(client, login, recording):
    alice, bob = login("alice"), login("bob")
    assert _evaluate(client, recording, "I think so.").status_code == 200  # 비로그인: 저장 안 됨
    for _ in range(3):
        assert _evaluate(client, recording, "I think so.", alice, mock_substitutions="TH:S").status_code == 200
    _evaluate(client, recording, "Thank you.", alice, mock_substitutions="TH:S")
    _evaluate(client, recording, "Walk down the street.", alice, mock_transcript="Blue whales eat krill daily.")
    _evaluate(client, recording, "I think so.", bob)

    hist = HistoryOut.model_validate(client.get("/me/history", headers=alice).json())
    assert len(hist.items) == 5 and hist.limit == get_settings().HISTORY_DEFAULT_LIMIT
    assert hist.items[0].status == "retry" and hist.items[0].retry_reason == "text_mismatch"  # 최신순
    assert hist.items[1].text == "Thank you." and hist.items[1].score is not None
    assert len(client.get("/me/history?limit=2", headers=alice).json()["items"]) == 2
    assert len(client.get("/me/history", headers=bob).json()["items"]) == 1

    weak = WeakPhonemesOut.model_validate(client.get("/me/weak-phonemes", headers=alice).json())
    assert weak.evaluations_used == 4  # retry 는 집계에서 뺀다
    top = weak.phonemes[0]
    assert top.phoneme == "TH" and top.error_count == 4 and top.count == 4 and top.error_rate == 1.0
    assert top.common_heard == "S" and top.tip and top.mean_gop < -1
    assert all(w.error_count == 0 for w in weak.phonemes[1:])
    assert len(client.get("/me/weak-phonemes?limit=1", headers=alice).json()["phonemes"]) == 1


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg/ffprobe not installed")
def test_evaluate_with_bad_token_is_401(client, recording):
    res = _evaluate(client, recording, "I think so.", {"Authorization": "Bearer nope"})
    _error(res, 401, "unauthorized")


def test_history_limit_capped(client, login):
    res = client.get("/me/history?limit=100000", headers=login())
    assert res.json()["limit"] == get_settings().HISTORY_MAX_LIMIT


# ---------------------------------------------------------------------------
# GoogleVerifier (실제 구현) — 테스트용 RSA 키로 서명한 진짜 형식의 id_token, HTTP 는 모킹
# ---------------------------------------------------------------------------
@pytest.fixture
def google_keys(mock_http):
    GoogleVerifier._jwks, GoogleVerifier._jwks_at = None, 0.0
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key(), as_dict=True)
    jwk |= {"kid": "k1", "alg": "RS256", "use": "sig"}
    mock_http.route("www.googleapis.com", lambda r: httpx.Response(200, json={"keys": [jwk]}))

    def sign(kid="k1", **claims):
        now = int(time.time())
        base = {"iss": "https://accounts.google.com", "aud": CLIENT_ID, "sub": "google-123", "iat": now,
                "exp": now + 3600, "email": "a@gmail.com", "email_verified": True, "name": "Alice"}
        return jwt.encode(base | claims, key, algorithm="RS256", headers={"kid": kid})

    yield sign
    GoogleVerifier._jwks, GoogleVerifier._jwks_at = None, 0.0


def test_google_id_token_verified(google_keys):
    who = GoogleVerifier().verify(google_keys(), "id_token")
    assert (who.provider, who.subject, who.email, who.name) == ("google", "google-123", "a@gmail.com", "Alice")


def test_google_unverified_email_not_stored(google_keys):
    assert GoogleVerifier().verify(google_keys(email_verified=False), "id_token").email is None


@pytest.mark.parametrize("claims, kid", [
    ({"aud": "someone-elses-app.apps.googleusercontent.com"}, "k1"),  # 다른 앱용 토큰
    ({"iss": "https://evil.example.com"}, "k1"),
    ({"exp": int(time.time()) - 3600}, "k1"),  # 만료
    ({}, "unknown-kid"),  # 구글 키가 아님
])
def test_google_id_token_rejected(google_keys, claims, kid):
    with pytest.raises(ProviderTokenError):
        GoogleVerifier().verify(google_keys(kid=kid, **claims), "id_token")


def test_google_id_token_signed_by_other_key(google_keys):
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    forged = jwt.encode({"iss": "accounts.google.com", "aud": CLIENT_ID, "sub": "x", "iat": int(time.time()),
                         "exp": int(time.time()) + 600}, other, algorithm="RS256", headers={"kid": "k1"})
    with pytest.raises(ProviderTokenError):
        GoogleVerifier().verify(forged, "id_token")


def test_google_jwks_cached(google_keys, mock_http):
    v = GoogleVerifier()
    v.verify(google_keys(), "id_token")
    v.verify(google_keys(sub="other"), "id_token")
    assert len(mock_http.calls_to("www.googleapis.com")) == 1


def test_unknown_kid_does_not_refetch_every_time(google_keys, mock_http):
    v = GoogleVerifier()
    v.verify(google_keys(), "id_token")
    for _ in range(3):
        with pytest.raises(ProviderTokenError):
            v.verify(google_keys(kid="nope"), "id_token")
    assert len(mock_http.calls_to("www.googleapis.com")) == 1  # 엉터리 kid 로 구글을 반복 호출하지 않음


@pytest.mark.parametrize("info, ok", [
    ({"aud": CLIENT_ID, "sub": "g-1", "expires_in": "3500", "email": "a@gmail.com", "email_verified": "true"}, True),
    ({"azp": CLIENT_ID, "aud": "other", "sub": "g-1", "expires_in": "100"}, True),  # azp 로 일치
    ({"aud": "someone-else", "sub": "g-1", "expires_in": "3500"}, False),  # 다른 앱의 access_token
    ({"aud": CLIENT_ID, "sub": "g-1", "expires_in": "0"}, False),
    ({"aud": CLIENT_ID, "expires_in": "3500"}, False),  # sub 없음
])
def test_google_access_token(mock_http, info, ok):
    mock_http.route("oauth2.googleapis.com", lambda r: httpx.Response(200, json=info))
    if ok:
        assert GoogleVerifier().verify("ya29.token", "access_token").subject == "g-1"
    else:
        with pytest.raises(ProviderTokenError):
            GoogleVerifier().verify("ya29.token", "access_token")


def test_google_access_token_invalid(mock_http):
    mock_http.route("oauth2.googleapis.com", lambda r: httpx.Response(400, json={"error": "invalid_token"}))
    with pytest.raises(ProviderTokenError):
        GoogleVerifier().verify("ya29.bad", "access_token")


def test_login_with_real_google_verifier_end_to_end(client, google_keys):
    """가짜 검증기 없이, 구글 형식의 id_token(테스트 키 서명)으로 실제 로그인 경로 전체."""
    res = client.post("/auth/login", json={"provider": "google", "id_token": google_keys()})
    body = LoginResponse.model_validate(res.json())
    assert body.user.email == "a@gmail.com" and body.user.nickname == "Alice"
    assert client.get("/me/history", headers={"Authorization": f"Bearer {body.access_token}"}).status_code == 200
    bad = client.post("/auth/login", json={"provider": "google", "id_token": google_keys(aud="other-app")})
    _error(bad, 401, "login_failed")
