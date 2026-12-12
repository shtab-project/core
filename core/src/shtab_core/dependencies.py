from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from shtab_core.constants import ACCESS_COOKIE
from shtab_core.db import get_session_factory
from shtab_core.exceptions import ForbiddenError
from shtab_core.models import User
from shtab_core.services.auth import AuthService
from shtab_core.services.plugins import PluginLoader, PluginManager
from shtab_core.services.projects import ProjectService
from shtab_core.services.setup import SetupService
from shtab_core.services.users import UserService
from shtab_core.sessions import Sessions
from shtab_core.uow import UnitOfWork


async def get_uow(
    session_factory: Annotated[
        async_sessionmaker[AsyncSession], Depends(get_session_factory)
    ],
) -> AsyncIterator[UnitOfWork]:
    async with UnitOfWork(session_factory) as uow:
        yield uow


Uow = Annotated[UnitOfWork, Depends(get_uow)]


def get_auth_service(uow: Uow) -> AuthService:
    return AuthService(uow)


Auth = Annotated[AuthService, Depends(get_auth_service)]


def get_setup_service(uow: Uow) -> SetupService:
    return SetupService(uow)


Setup = Annotated[SetupService, Depends(get_setup_service)]


def get_user_service(uow: Uow) -> UserService:
    return UserService(uow)


Users = Annotated[UserService, Depends(get_user_service)]


def get_project_service(uow: Uow) -> ProjectService:
    return ProjectService(uow)


Projects = Annotated[ProjectService, Depends(get_project_service)]


def get_plugin_loader(request: Request) -> PluginLoader:
    loader = getattr(request.app.state, "plugin_loader", None)
    if not loader:
        loader = PluginLoader(request.app)
        request.app.state.plugin_loader = loader
    return loader


def get_plugin_manager(
    uow: Uow, plugin_loader: Annotated[PluginLoader, Depends(get_plugin_loader)]
) -> PluginManager:
    return PluginManager(uow, plugin_loader)


Plugins = Annotated[PluginManager, Depends(get_plugin_manager)]


async def current_user(request: Request, auth: Auth, sessions: Sessions) -> User:
    token = request.cookies.get(ACCESS_COOKIE)
    payload = await sessions.authenticate(token, "access") if token else None
    return await auth.current_user(payload.user_id if payload else None)


CurrentUser = Annotated[User, Depends(current_user)]


async def require_admin(user: CurrentUser) -> User:
    if not user.is_admin:
        raise ForbiddenError("Admins only")
    return user


AdminUser = Annotated[User, Depends(require_admin)]


def get_admin_plugin_manager(_: AdminUser, plugins: Plugins) -> PluginManager:
    """Plugin management, only after the admin check."""
    return plugins


AdminPlugins = Annotated[PluginManager, Depends(get_admin_plugin_manager)]
