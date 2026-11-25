def test_health(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_health_version_matches_schema_doc(client):
    """/health 의 version 이 스키마 문서 버전과 같아야 예전 서버를 알아볼 수 있다."""
    import re
    from pathlib import Path

    doc = (Path(__file__).resolve().parents[1] / "docs" / "api_schema.md").read_text(encoding="utf-8")
    doc_version = re.search(r"초안 v(\d+\.\d+)", doc).group(1)
    body = client.get("/health").json()
    assert body["version"].startswith(doc_version + ".")
    assert client.get("/openapi.json").json()["info"]["version"] == body["version"]


def test_unknown_route_uses_error_format(client):
    res = client.get("/nope")
    assert res.status_code == 404
    assert res.json() == {"code": "not_found", "message": "Not Found"}


def test_cors_preflight(client):
    res = client.options(
        "/evaluate",
        headers={"Origin": "http://localhost:8081", "Access-Control-Request-Method": "POST"},
    )
    assert res.status_code == 200
    assert "access-control-allow-origin" in res.headers
