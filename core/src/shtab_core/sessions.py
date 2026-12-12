"""Which JWTs were cancelled before they expired.

Tokens are stateless; Redis keeps only two kinds of marks, each living no longer
than the tokens it cancels:
    revoked-token:<jti>      a token that was logged out
    revoked-before:<user id> the time before which all of the user's tokens are void
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends
from redis.asyncio import Redis

from shtab_core.config import settings
from shtab_core.exceptions import UnauthorizedError
from shtab_core.tokens import REFRESH_TTL, TokenPayload, TokenType, verify_token

redis = Redis.from_url(settings.redis_url, decode_responses=True)  # type: ignore


def _token_key(jti: str) -> str:
    return f"revoked-token:{jti}"


def _user_key(user_id: uuid.UUID) -> str:
    return f"revoked-before:{user_id}"


def _peek(token: str | None, token_type: TokenType) -> TokenPayload | None:
    """The payload of a token that is still valid, else `None`."""
    try:
        return verify_token(token, token_type) if token else None
    except UnauthorizedError:
        return None


@dataclass
class SessionStore:
    client: Redis

    async def authenticate(self, token: str, token_type: TokenType) -> TokenPayload:
        """Verify the token and check that nobody cancelled it."""
        payload = verify_token(token, token_type)
        token_mark, user_mark = await self.client.mget(  # type: ignore[misc]
            _token_key(payload.jti), _user_key(payload.user_id)
        )
        if token_mark or (user_mark and payload.iat < float(user_mark)):
            raise UnauthorizedError("Token revoked")
        return payload

    async def revoke(self, *payloads: TokenPayload) -> None:
        """Cancel tokens for what is left of their lifetime."""
        now = datetime.now(UTC).timestamp()

        async with self.client.pipeline(transaction=True) as pipe:
            for payload in payloads:
                pipe.set(_token_key(payload.jti), "1", ex=int(payload.exp - now) + 1)
            await pipe.execute()

    async def logout(self, access_token: str | None, refresh_token: str | None) -> None:
        """Cancel both tokens of this browser."""
        payloads = (_peek(access_token, "access"), _peek(refresh_token, "refresh"))
        await self.revoke(*filter(None, payloads))

    async def revoke_user(self, user_id: uuid.UUID) -> None:
        """Void all tokens issued so far (e.g. the account is disabled or reset)."""
        await self.client.set(
            _user_key(user_id),
            str(datetime.now(UTC).timestamp()),
            ex=int(REFRESH_TTL.total_seconds()),
        )


def get_sessions() -> SessionStore:
    return SessionStore(redis)


Sessions = Annotated[SessionStore, Depends(get_sessions)]
