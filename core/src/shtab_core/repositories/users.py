from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from shtab_core.models import User


@dataclass
class UserRepository:
    """Users. The caller ends the transaction."""

    session: AsyncSession

    async def get(self, user_id: uuid.UUID) -> User | None:
        return await self.session.get(User, user_id)

    async def list(self) -> list[User]:
        query = select(User).order_by(User.created_at, User.id)
        users = await self.session.scalars(query)
        return list(users)

    async def get_by_username(self, username: str) -> User | None:
        query = select(User).where(func.lower(User.username) == username.lower())
        return await self.session.scalar(query)

    async def create(self, username: str, name: str, email: str | None = None) -> User:
        user = User(username=username, name=name, email=email)
        self.session.add(user)
        return user

    async def set_password_hash(self, user: User, password_hash: str) -> User:
        user.password_hash = password_hash
        return user

    async def mark_login(self, user: User, at: datetime) -> User:
        user.last_login_at = at
        return user

    async def count_admins(self) -> int:
        admin_count = await self.session.scalar(
            select(func.count()).select_from(User).where(User.is_admin, User.is_active)
        )
        return admin_count or 0

    async def update_roles(
        self,
        user: User,
        *,
        is_admin: bool | None = None,
        is_trusted: bool | None = None,
        is_active: bool | None = None,
    ) -> User:
        if is_active is not None:
            user.is_active = is_active
        if is_admin is not None:
            user.is_admin = is_admin
        if is_trusted is not None:
            user.is_trusted = is_trusted
        return user
