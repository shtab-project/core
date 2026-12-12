"""Password hashing: Argon2id, run off the event loop."""

import asyncio

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher()
# Checked when the account is unknown or has no password, so that case takes
# as long as a wrong password and the response doesn't reveal which usernames exist.
_DUMMY_HASH = _hasher.hash("shtab")


async def hash_password(password: str) -> str:
    return await asyncio.to_thread(_hasher.hash, password)


async def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        matches = await asyncio.to_thread(
            _hasher.verify, password_hash or _DUMMY_HASH, password
        )
    except (VerificationError, InvalidHashError):
        return False
    return matches and bool(password_hash)
