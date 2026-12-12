"""JWT access and refresh tokens (HS256), kept in HttpOnly cookies."""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Literal

import jwt
from jwt.exceptions import ExpiredSignatureError, InvalidTokenError

from shtab_core.config import settings
from shtab_core.exceptions import UnauthorizedError

ALGORITHM = "HS256"
ACCESS_TTL = timedelta(minutes=15)
REFRESH_TTL = timedelta(days=7)

TokenType = Literal["access", "refresh"]


def _now() -> float:
    return datetime.now(UTC).timestamp()


@dataclass(frozen=True)
class TokenPayload:
    user_id: uuid.UUID
    token_type: TokenType
    exp: float
    iat: float = field(default_factory=_now)
    jti: str = field(default_factory=lambda: str(uuid.uuid4()))

    def claims(self) -> dict[str, object]:
        return {
            "sub": str(self.user_id),
            "token_type": self.token_type,
            "exp": self.exp,
            "iat": self.iat,
            "jti": self.jti,
        }


@dataclass(frozen=True)
class TokenPair:
    access_token: str
    refresh_token: str


def create_token(user_id: uuid.UUID, token_type: TokenType, ttl: timedelta) -> str:
    payload = TokenPayload(user_id, token_type, exp=_now() + ttl.total_seconds())
    return jwt.encode(payload.claims(), settings.secret_key, algorithm=ALGORITHM)


def issue_pair(user_id: uuid.UUID) -> TokenPair:
    return TokenPair(
        access_token=create_token(user_id, "access", ACCESS_TTL),
        refresh_token=create_token(user_id, "refresh", REFRESH_TTL),
    )


def verify_token(token: str, token_type: TokenType) -> TokenPayload:
    """The payload of a valid token of the given type; otherwise 401."""
    try:
        claims = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[ALGORITHM],
            options={"require": ["exp", "iat", "sub", "jti"]},
        )
        if claims.get("token_type") != token_type:
            raise InvalidTokenError
        return TokenPayload(
            user_id=uuid.UUID(claims["sub"]),
            token_type=token_type,
            exp=claims["exp"],
            iat=claims["iat"],
            jti=claims["jti"],
        )
    except ExpiredSignatureError:
        raise UnauthorizedError("Token expired") from None
    except (InvalidTokenError, ValueError):
        raise UnauthorizedError("Invalid token") from None
