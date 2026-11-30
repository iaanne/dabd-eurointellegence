"""API baca Gold dengan JWT dan audit log (F-10 API, F-16).

Tiga endpoint baca memakai query Gold yang sama dengan dashboard. Autentikasi
memakai JWT HS256, peran admin/operator/viewer, dan aksi sensitif dicatat ke
``data/audit/api.jsonl``.
"""

from __future__ import annotations

import logging
import os
import time
from collections import defaultdict, deque
from typing import Annotated

import jwt
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from ..gold.queries import render_query
from .audit import read_events, record
from .auth import (
    ROLES,
    Principal,
    create_token,
    decode_token,
    load_users,
    token_ttl_minutes,
    verify_password,
)
from .trino import run_query

load_dotenv()

LOG = logging.getLogger("eurogrid.api")

app = FastAPI(
    title="EuroGrid Intelligence API",
    version="0.1.0",
    description=(
        "API baca lapisan Gold. Autentikasi JWT dengan peran admin, operator, "
        "dan viewer. Dokumentasi interaktif ada di /docs."
    ),
)

bearer = HTTPBearer(auto_error=False)

_RATE_LIMIT_WINDOW_SECONDS = 60.0
_RATE_LIMIT_BUCKETS: defaultdict[str, deque[float]] = defaultdict(deque)


def rate_limit_per_minute() -> int:
    """Batas request per menit per IP (0 = nonaktif)."""
    raw = os.getenv("API_RATE_LIMIT_PER_MINUTE", "60").strip()
    try:
        return max(0, int(raw))
    except ValueError:
        return 60


def reset_rate_limiter() -> None:
    """Kosongkan state rate limiter (berguna untuk pengujian)."""
    _RATE_LIMIT_BUCKETS.clear()


@app.middleware("http")
async def enforce_rate_limit(request: Request, call_next):
    """Batasi jumlah permintaan per IP menggunakan sliding window 60 detik."""
    limit = rate_limit_per_minute()
    if limit > 0 and request.url.path != "/health":
        client_ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        bucket = _RATE_LIMIT_BUCKETS[client_ip]
        while bucket and (now - bucket[0]) >= _RATE_LIMIT_WINDOW_SECONDS:
            bucket.popleft()
        if len(bucket) >= limit:
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"detail": "Terlalu banyak permintaan. Coba lagi nanti."},
                headers={"Retry-After": "60"},
            )
        bucket.append(now)
    return await call_next(request)


class TokenRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    expires_in: int


def require_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Principal:
    """Validasi bearer token dan kembalikan identitas pemanggil."""
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token tidak ada. Kirim header Authorization: Bearer <token>.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        return decode_token(credentials.credentials)
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token kedaluwarsa. Minta token baru.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token tidak valid.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def require_role(*roles: str):
    """Batasi endpoint ke peran tertentu."""

    def dependency(
        principal: Annotated[Principal, Depends(require_user)],
    ) -> Principal:
        if principal.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Peran {principal.role} tidak boleh mengakses endpoint ini. "
                    f"Dibutuhkan: {', '.join(roles)}."
                ),
            )
        return principal

    return dependency


@app.get("/health", tags=["operasional"])
def health() -> dict[str, str]:
    """Cek hidup proses API tanpa autentikasi."""
    return {"status": "ok"}


@app.post("/auth/token", response_model=TokenResponse, tags=["autentikasi"])
def issue_token(body: TokenRequest, request: Request) -> TokenResponse:
    """Tukar nama akun dan kata sandi menjadi JWT."""
    client = request.client.host if request.client else None
    try:
        user = load_users().get(body.username)
    except ValueError as exc:
        LOG.error("Konfigurasi akun tidak valid: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Konfigurasi akun API tidak valid.",
        ) from exc

    if user is None or not verify_password(body.password, user.password_hash):
        record("auth_failed", username=body.username, client=client)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Nama akun atau kata sandi salah.",
        )

    token = create_token(user.username, user.role)
    record("auth_success", username=user.username, role=user.role, client=client)
    return TokenResponse(
        access_token=token,
        role=user.role,
        expires_in=token_ttl_minutes() * 60,
    )


def _run_gold_query(
    name: str,
    *,
    start: str,
    end: str,
    country: str,
    bzn: str,
    principal: Principal,
) -> dict:
    try:
        sql = render_query(
            name,
            start_date=start,
            end_date=end,
            country=country,
            bzn=bzn,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    try:
        columns, rows = run_query(sql)
    except Exception as exc:  # noqa: BLE001 - pesan diteruskan sebagai 503
        LOG.error("Query %s gagal: %s", name, exc)
        record(
            "query_failed",
            username=principal.username,
            role=principal.role,
            query=name,
            error=str(exc),
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Trino tidak dapat dibaca. Periksa service trino dan tabel Gold.",
        ) from exc

    return {
        "query": name,
        "row_count": len(rows),
        "columns": columns,
        "rows": rows,
    }


@app.get("/v1/mix/hourly", tags=["Gold"])
def hourly_mix(
    start: str = Query(description="Tanggal awal, format YYYY-MM-DD."),
    end: str = Query(description="Tanggal akhir, format YYYY-MM-DD."),
    country: str = Query(default="de", description="Kode negara, misalnya de."),
    principal: Principal = Depends(require_user),
) -> dict:
    """Bauran pembangkitan per jam per jenis energi."""
    return _run_gold_query(
        "hourly_generation_mix",
        start=start,
        end=end,
        country=country,
        bzn="DE-LU",
        principal=principal,
    )


@app.get("/v1/price/daily", tags=["Gold"])
def daily_price(
    start: str = Query(description="Tanggal awal, format YYYY-MM-DD."),
    end: str = Query(description="Tanggal akhir, format YYYY-MM-DD."),
    bzn: str = Query(default="DE-LU", description="Zona harga, misalnya DE-LU."),
    principal: Principal = Depends(require_user),
) -> dict:
    """Ringkasan harga day-ahead harian per zona."""
    return _run_gold_query(
        "daily_price_summary",
        start=start,
        end=end,
        country="de",
        bzn=bzn,
        principal=principal,
    )


@app.get("/v1/predictions", tags=["Gold"])
def predictions(
    start: str = Query(description="Tanggal awal, format YYYY-MM-DD."),
    end: str = Query(description="Tanggal akhir, format YYYY-MM-DD."),
    country: str = Query(default="de", description="Kode negara, misalnya de."),
    principal: Principal = Depends(require_user),
) -> dict:
    """Prediksi beban model dan beban aktual pada rentang tanggal."""
    return _run_gold_query(
        "load_forecast_vs_actual",
        start=start,
        end=end,
        country=country,
        bzn="DE-LU",
        principal=principal,
    )


@app.get("/v1/admin/audit", tags=["admin"])
def admin_audit(
    limit: int = Query(default=50, ge=1, le=500),
    principal: Principal = Depends(require_role("admin")),
) -> dict:
    """Baca audit log terakhir. Hanya admin."""
    record("admin_audit_read", username=principal.username, role=principal.role)
    events = read_events(limit)
    return {"count": len(events), "events": events}


@app.get("/v1/me", tags=["autentikasi"])
def me(
    principal: Annotated[Principal, Depends(require_user)],
) -> dict[str, str]:
    """Kembalikan identitas dan peran dari token."""
    return {"username": principal.username, "role": principal.role}


@app.get("/v1/roles", tags=["autentikasi"])
def roles() -> dict[str, list[str]]:
    """Daftar peran yang dikenal API."""
    return {"roles": list(ROLES)}
