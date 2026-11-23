def test_health(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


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
