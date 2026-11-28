import pytest

from app.schemas.error import ErrorResponse
from app.schemas.evaluate import EvaluateResponse


def _post(client, files=None, data=None):
    return client.post("/evaluate", files=files, data=data)


def _assert_error(res, status, code):
    assert res.status_code == status, res.text
    body = ErrorResponse.model_validate(res.json())
    assert body.code == code
    assert body.message


def test_evaluate_ok(client, wav_bytes):
    res = _post(
        client,
        files={"audio": ("rec.wav", wav_bytes, "audio/wav")},
        data={"text": "I really like it."},
    )
    assert res.status_code == 200, res.text
    body = EvaluateResponse.model_validate(res.json())
    assert body.status == "ok"
    assert body.meta.model_backend == "mock"  # 가짜 응답이 아니라 mock 모델로 실제 파이프라인을 거친 결과
    assert body.meta.latency_ms > 0
    assert body.words and body.sentence
    assert [w.word for w in body.words] == ["I", "really", "like", "it"]


def test_missing_audio(client):
    _assert_error(_post(client, data={"text": "hello"}), 400, "missing_audio")


def test_audio_sent_as_plain_field(client):
    _assert_error(_post(client, data={"text": "hello", "audio": "not-a-file"}), 400, "missing_audio")


def test_missing_both_reports_audio_first(client):
    _assert_error(_post(client, data={"dummy": "x"}), 400, "missing_audio")


def test_missing_text(client, wav_bytes):
    _assert_error(_post(client, files={"audio": ("a.wav", wav_bytes)}), 400, "missing_text")


@pytest.mark.parametrize("text", ["", "   ", "\n\t"])
def test_blank_text(client, wav_bytes, text):
    res = _post(client, files={"audio": ("a.wav", wav_bytes)}, data={"text": text})
    _assert_error(res, 400, "missing_text")


def test_empty_audio_file(client):
    res = _post(client, files={"audio": ("a.wav", b"")}, data={"text": "hello"})
    _assert_error(res, 400, "empty_audio")


def test_file_too_large(client, monkeypatch, wav_bytes):
    from app.core.config import get_settings

    monkeypatch.setenv("MAX_UPLOAD_BYTES", "1000")
    get_settings.cache_clear()
    res = _post(client, files={"audio": ("a.wav", wav_bytes)}, data={"text": "hello"})
    _assert_error(res, 413, "file_too_large")


@pytest.mark.parametrize("ok", [True, False])
def test_temp_dir_cleaned_after_request(client, upload_root, wav_bytes, ok):
    files = {"audio": ("a.wav", wav_bytes if ok else b"")}
    res = _post(client, files=files, data={"text": "hello"})
    assert res.status_code == (200 if ok else 400)
    assert upload_root.exists()  # 요청 중 생성됐고
    assert list(upload_root.iterdir()) == []  # 응답 후 비워졌다


def test_saved_file_name_is_sanitized(monkeypatch, client, upload_root, wav_bytes):
    """원본 파일명은 쓰지 않고 안전한 확장자만 남긴다."""
    import app.api.evaluate as ev

    seen = []
    original = ev.save_upload

    async def spy(upload, dest_dir):
        path = await original(upload, dest_dir)
        seen.append(path)
        return path

    monkeypatch.setattr(ev, "save_upload", spy)
    _post(client, files={"audio": ("../../evil name.wav", wav_bytes)}, data={"text": "hi"})
    _post(client, files={"audio": ("x.we/ird", wav_bytes)}, data={"text": "hi"})
    assert [p.name for p in seen] == ["input.wav", "input"]
    assert all(p.parent.parent == upload_root for p in seen)


def test_openapi_documents_evaluate(client):
    spec = client.get("/openapi.json").json()
    op = spec["paths"]["/evaluate"]["post"]
    assert "multipart/form-data" in op["requestBody"]["content"]
    assert {"200", "400", "413"} <= set(op["responses"])


def test_empty_env_values_are_ignored(monkeypatch):
    from app.core.config import Settings

    monkeypatch.setenv("MAX_UPLOAD_BYTES", "")
    monkeypatch.setenv("UPLOAD_TMP_DIR", "")
    s = Settings(_env_file=None)
    assert s.MAX_UPLOAD_BYTES is None and s.UPLOAD_TMP_DIR is None
