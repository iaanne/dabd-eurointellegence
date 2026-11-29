from __future__ import annotations

import jwt
import pytest

from eurogrid.api.auth import (
    Principal,
    create_token,
    decode_token,
    hash_password,
    load_users,
    verify_password,
)


def test_hash_dan_verify_password() -> None:
    encoded = hash_password("rahasia", iterations=1_000)

    assert encoded.startswith("pbkdf2_sha256$")
    assert verify_password("rahasia", encoded)
    assert not verify_password("salah", encoded)


def test_verify_password_menolak_hash_rusak() -> None:
    assert not verify_password("apa saja", "bukan-hash")
    assert not verify_password("apa saja", "sha1$1$aa$bb")


def test_token_berisi_subjek_dan_peran(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("API_JWT_SECRET", "rahasia-tes-yang-cukup-panjang-untuk-hs256-32byte")
    monkeypatch.setenv("API_TOKEN_TTL_MINUTES", "10")

    token = create_token("nadia", "operator")
    principal = decode_token(token)

    assert principal == Principal(username="nadia", role="operator")


def test_token_kedaluwarsa_ditolak(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("API_JWT_SECRET", "rahasia-tes-yang-cukup-panjang-untuk-hs256-32byte")
    monkeypatch.setenv("API_TOKEN_TTL_MINUTES", "-1")

    token = create_token("nadia", "viewer")

    with pytest.raises(jwt.ExpiredSignatureError):
        decode_token(token)


def test_token_dengan_rahasia_lain_ditolak(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("API_JWT_SECRET", "rahasia-a-yang-cukup-panjang-untuk-hs256-32byte")
    token = create_token("nadia", "viewer")
    monkeypatch.setenv("API_JWT_SECRET", "rahasia-b-yang-cukup-panjang-untuk-hs256-32byte")

    with pytest.raises(jwt.InvalidSignatureError):
        decode_token(token)


def test_load_users_dari_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    hashed = hash_password("sandi", iterations=1_000)
    monkeypatch.setenv(
        "EUROGRID_API_USERS",
        f"nadia:{hashed}:admin, budi:{hashed}:viewer",
    )

    users = load_users()

    assert users["nadia"].role == "admin"
    assert users["budi"].role == "viewer"


def test_load_users_format_salah(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EUROGRID_API_USERS", "nadia-tanpa-pemisah")

    with pytest.raises(ValueError, match="Format"):
        load_users()


def test_load_users_peran_tidak_dikenal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EUROGRID_API_USERS", "nadia:hash:raja")

    with pytest.raises(ValueError, match="Peran"):
        load_users()
