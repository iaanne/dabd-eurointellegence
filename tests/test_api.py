from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from eurogrid.api.app import app, reset_rate_limiter
from eurogrid.api.audit import record
from eurogrid.api.auth import hash_password


@pytest.fixture(autouse=True)
def api_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    reset_rate_limiter()
    viewer = hash_password("sandi-viewer", iterations=1_000)
    admin = hash_password("sandi-admin", iterations=1_000)
    monkeypatch.setenv("API_JWT_SECRET", "rahasia-tes-yang-cukup-panjang-untuk-hs256-32byte")
    monkeypatch.setenv("API_TOKEN_TTL_MINUTES", "30")
    monkeypatch.setenv(
        "EUROGRID_API_USERS",
        f"viewer:{viewer}:viewer,admin:{admin}:admin",
    )
    monkeypatch.setenv("EUROGRID_DATA_DIR", str(tmp_path))


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def fake_trino(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    calls: dict[str, str] = {}

    def fake_run_query(sql: str) -> tuple[list[str], list[list]]:
        calls["sql"] = sql
        return ["country", "avg_mw"], [["de", 50000.0]]

    monkeypatch.setattr("eurogrid.api.app.run_query", fake_run_query)
    return calls


def token_for(client: TestClient, username: str, password: str) -> str:
    response = client.post(
        "/auth/token", json={"username": username, "password": password}
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def read_audit(tmp_path: Path) -> list[dict]:
    path = tmp_path / "audit" / "api.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_health_tanpa_token(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_token_valid_mengembalikan_peran(client: TestClient) -> None:
    response = client.post(
        "/auth/token", json={"username": "viewer", "password": "sandi-viewer"}
    )

    body = response.json()
    assert response.status_code == 200
    assert body["token_type"] == "bearer"
    assert body["role"] == "viewer"
    assert body["expires_in"] == 30 * 60

    me = client.get("/v1/me", headers=auth_header(body["access_token"]))
    assert me.status_code == 200
    assert me.json() == {"username": "viewer", "role": "viewer"}


def test_token_salah_ditolak_dan_dicatat(
    client: TestClient, tmp_path: Path
) -> None:
    response = client.post(
        "/auth/token", json={"username": "viewer", "password": "salah"}
    )

    assert response.status_code == 401
    assert "salah" in response.json()["detail"]
    events = read_audit(tmp_path)
    assert events[-1]["event"] == "auth_failed"
    assert events[-1]["username"] == "viewer"


def test_endpoint_baca_butuh_token(client: TestClient) -> None:
    response = client.get("/v1/price/daily?start=2026-11-01&end=2026-11-07")

    assert response.status_code == 401
    assert "Token" in response.json()["detail"]


def test_endpoint_baca_memakai_query_gold(
    client: TestClient, fake_trino: dict[str, str]
) -> None:
    token = token_for(client, "viewer", "sandi-viewer")

    response = client.get(
        "/v1/price/daily?start=2026-11-01&end=2026-11-07&bzn=DE-LU",
        headers=auth_header(token),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["query"] == "daily_price_summary"
    assert body["row_count"] == 1
    assert body["columns"] == ["country", "avg_mw"]
    assert "DATE '2026-11-01'" in fake_trino["sql"]
    assert "bzn = 'DE-LU'" in fake_trino["sql"]


def test_tanggal_invalid_menghasilkan_422(
    client: TestClient, fake_trino: dict[str, str]
) -> None:
    token = token_for(client, "viewer", "sandi-viewer")

    response = client.get(
        "/v1/mix/hourly?start=2026-13-45&end=2026-11-07",
        headers=auth_header(token),
    )

    assert response.status_code == 422
    assert "tidak valid" in response.json()["detail"]
    assert "sql" not in fake_trino


def test_viewer_ditolak_di_endpoint_admin(
    client: TestClient, tmp_path: Path
) -> None:
    token = token_for(client, "viewer", "sandi-viewer")

    response = client.get("/v1/admin/audit", headers=auth_header(token))

    assert response.status_code == 403
    assert "viewer" in response.json()["detail"]


def test_admin_bisa_membaca_audit_dan_aksesnya_dicatat(
    client: TestClient, tmp_path: Path
) -> None:
    token = token_for(client, "admin", "sandi-admin")

    response = client.get("/v1/admin/audit?limit=10", headers=auth_header(token))

    assert response.status_code == 200
    assert response.json()["count"] >= 1
    events = read_audit(tmp_path)
    assert events[-1]["event"] == "admin_audit_read"
    assert events[-1]["username"] == "admin"


def test_token_kedaluwarsa_ditolak(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("API_TOKEN_TTL_MINUTES", "-1")
    token = token_for(client, "viewer", "sandi-viewer")

    response = client.get("/v1/predictions?start=2026-11-01&end=2026-11-07",
                          headers=auth_header(token))

    assert response.status_code == 401
    assert "kedaluwarsa" in response.json()["detail"]


def test_trino_gagal_menghasilkan_503_dan_audit(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def gagal(_: str) -> tuple[list[str], list[list]]:
        raise RuntimeError("koneksi ditolak")

    monkeypatch.setattr("eurogrid.api.app.run_query", gagal)
    token = token_for(client, "viewer", "sandi-viewer")

    response = client.get(
        "/v1/predictions?start=2026-11-01&end=2026-11-07",
        headers=auth_header(token),
    )

    assert response.status_code == 503
    assert "Trino" in response.json()["detail"]
    events = read_audit(tmp_path)
    assert events[-1]["event"] == "query_failed"


def test_openapi_tersedia(client: TestClient) -> None:
    response = client.get("/openapi.json")

    assert response.status_code == 200
    paths = response.json()["paths"]
    assert "/v1/price/daily" in paths
    assert "/v1/admin/audit" in paths


def test_rate_limiting_429(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("API_RATE_LIMIT_PER_MINUTE", "2")
    reset_rate_limiter()

    assert client.get("/v1/roles").status_code == 200
    assert client.get("/v1/roles").status_code == 200
    limited = client.get("/v1/roles")
    assert limited.status_code == 429
    assert "Terlalu banyak" in limited.json()["detail"]
    # /health tetap bebas dari rate limit agar healthcheck container aman.
    assert client.get("/health").status_code == 200


def test_audit_log_rotasi(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("API_AUDIT_MAX_BYTES", "100")
    monkeypatch.setenv("API_AUDIT_BACKUPS", "3")

    for i in range(5):
        record("test_rotasi", seq=i, detail="x" * 60)

    audit_dir = tmp_path / "audit"
    assert (audit_dir / "api.jsonl").is_file()
    assert (audit_dir / "api.jsonl.1").is_file()
