"""Autentikasi JWT dan peran untuk API EuroGrid (F-16).

Akun disimpan di variabel lingkungan ``EUROGRID_API_USERS`` dengan format
``nama:hash:peran`` dipisahkan koma. Hash dibuat oleh ``eurogrid hash-password``.
Bila variabel kosong, API memakai tiga akun demo dengan kata sandi sama dengan
nama akun. Akun demo hanya untuk demonstrasi di localhost.
"""

from __future__ import annotations

import logging
import os
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt

from .passwords import hash_password, verify_password

LOG = logging.getLogger(__name__)

ROLES = ("admin", "operator", "viewer")
DEMO_USERNAMES = ("viewer", "operator", "admin")

_FALLBACK_SECRET = secrets.token_urlsafe(32)


@dataclass(frozen=True)
class User:
    username: str
    password_hash: str
    role: str


@dataclass(frozen=True)
class Principal:
    username: str
    role: str


_DEMO_USERS = {
    username: User(
        username=username,
        password_hash=hash_password(username),
        role=username,
    )
    for username in DEMO_USERNAMES
}


def load_users() -> dict[str, User]:
    """Baca akun dari environment, atau pakai akun demo bila belum diisi."""
    raw = os.getenv("EUROGRID_API_USERS", "").strip()
    if not raw:
        LOG.warning(
            "EUROGRID_API_USERS kosong; memakai akun demo viewer/operator/admin."
        )
        return dict(_DEMO_USERS)

    users: dict[str, User] = {}
    for entry in raw.split(","):
        parts = entry.strip().split(":")
        if len(parts) != 3:
            raise ValueError(
                "Format EUROGRID_API_USERS salah. Gunakan nama:hash:peran "
                "dipisahkan koma."
            )
        username, password_hash, role = (part.strip() for part in parts)
        if role not in ROLES:
            raise ValueError(
                f"Peran {role!r} tidak dikenal. Pilihan: {', '.join(ROLES)}."
            )
        users[username] = User(username, password_hash, role)
    return users


def jwt_secret() -> str:
    """Rahasia JWT dari environment, dengan fallback sementara untuk lokal."""
    return os.getenv("API_JWT_SECRET", "").strip() or _FALLBACK_SECRET


def token_ttl_minutes() -> int:
    return int(os.getenv("API_TOKEN_TTL_MINUTES", "60"))


def create_token(username: str, role: str) -> str:
    """Buat JWT HS256 berisi subjek, peran, dan masa berlaku."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": username,
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=token_ttl_minutes()),
    }
    return jwt.encode(payload, jwt_secret(), algorithm="HS256")


def decode_token(token: str) -> Principal:
    """Validasi JWT dan kembalikan identitas pemanggil."""
    payload = jwt.decode(token, jwt_secret(), algorithms=["HS256"])
    username = payload.get("sub")
    role = payload.get("role")
    if not username or role not in ROLES:
        raise jwt.InvalidTokenError("Token tidak memuat subjek atau peran yang sah.")
    return Principal(username=str(username), role=str(role))
