import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from shtab_core.exceptions import ForbiddenError, InvalidInputError, UnauthorizedError
from shtab_core.models import User
from shtab_core.passwords import hash_password, verify_password
from shtab_core.uow import UnitOfWork


@dataclass
class AuthService:
    uow: UnitOfWork

    async def login(self, username: str, password: str) -> User:
        user = await self.uow.users.get_by_username(username)
        valid = await verify_password(user.password_hash if user else None, password)
        if not user or not valid:
            raise UnauthorizedError("Invalid username or password")
        if not user.is_active:
            raise ForbiddenError("Account disabled by an admin")
        async with self.uow.transaction():
            await self.uow.users.mark_login(user, datetime.now(UTC))

        return user

    async def set_password(self, user_id: uuid.UUID, password: str) -> User:
        """Set the password after a valid invite and count it as a login."""
        user = await self.uow.users.get(user_id)
        if not user:
            raise InvalidInputError("Invalid or expired invite")
        if not user.is_active:
            raise ForbiddenError("Account disabled by an admin")
        password_hash = await hash_password(password)
        async with self.uow.transaction():
            await self.uow.users.set_password_hash(user, password_hash)
            await self.uow.users.mark_login(user, datetime.now(UTC))

        return user

    async def current_user(self, user_id: uuid.UUID | None) -> User:
        user = await self.uow.users.get(user_id) if user_id else None
        if not user or not user.is_active:
            raise UnauthorizedError("Login required")
        return user
