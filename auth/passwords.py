"""Password hashing with the standard library.

scrypt is memory-hard and available in `hashlib`, so no dependency and no paid
service is needed. The stored string carries its parameters, which lets the cost
be raised later without invalidating existing hashes.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
SALT_BYTES = 16
KEY_BYTES = 32
MIN_PASSWORD_LENGTH = 8


class PasswordError(ValueError):
    """The password is too short or the stored hash is malformed."""


def validate_new_password(password: str) -> None:
    if not isinstance(password, str) or len(password.strip()) < MIN_PASSWORD_LENGTH:
        raise PasswordError(
            f"Use a password of at least {MIN_PASSWORD_LENGTH} characters."
        )


def hash_password(password: str) -> str:
    validate_new_password(password)
    salt = secrets.token_bytes(SALT_BYTES)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=KEY_BYTES,
    )
    return (
        f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}"
        f"${salt.hex()}${derived.hex()}"
    )


def verify_password(password: str, encoded: str | None) -> bool:
    if not encoded:
        return False
    try:
        scheme, n, r, p, salt_hex, hash_hex = encoded.split("$")
        if scheme != "scrypt":
            return False
        derived = hashlib.scrypt(
            (password or "").encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(bytes.fromhex(hash_hex)),
        )
        return hmac.compare_digest(derived.hex(), hash_hex)
    except (ValueError, TypeError):
        return False
