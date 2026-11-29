"""Hash kata sandi dengan PBKDF2-SHA256, tanpa dependensi eksternal.

Modul ini terpisah dari ``auth`` agar perintah CLI ``eurogrid hash-password``
tidak memerlukan PyJWT.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

PBKDF2_ITERATIONS = 260_000


def hash_password(password: str, *, iterations: int = PBKDF2_ITERATIONS) -> str:
    """Hasilkan hash PBKDF2-SHA256 dengan salt acak."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), iterations
    )
    return f"pbkdf2_sha256${iterations}${salt}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    """Bandingkan kata sandi dengan hash tersimpan secara constant-time."""
    try:
        algorithm, iterations, salt, expected = encoded.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt),
            int(iterations),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest.hex(), expected)
