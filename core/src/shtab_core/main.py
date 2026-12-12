from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from urllib.parse import urlencode

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse, RedirectResponse, Response

from shtab_core.db import get_session_factory
from shtab_core.exceptions import (
    BadGatewayError,
    ConflictError,
    ForbiddenError,
    InvalidInputError,
    NotFoundError,
    ServiceError,
    TooManyRequestsError,
    UnauthorizedError,
)
from shtab_core.mcp_gateway import mount_mcp
from shtab_core.routers import (
    auth,
    docs,
    mcp_tokens,
    plugin_ui,
    plugins,
    setup,
    users,
)
from shtab_core.services.plugins import PluginLoader
from shtab_core.uow import UnitOfWork


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncGenerator[None]:
    # Same factory as HTTP requests; tests override it.
    factory_provider = application.dependency_overrides.get(
        get_session_factory, get_session_factory
    )
    loader = getattr(application.state, "plugin_loader", None)
    if not loader:
        loader = PluginLoader(application)
        application.state.plugin_loader = loader

    async with UnitOfWork(factory_provider()) as uow:
        for plugin in await uow.plugins.list_all():
            loader.restore(plugin)

    async with application.state.mcp.session_manager.run():
        yield


async def service_error_handler(request: Request, exc: Exception) -> Response:
    """Registered for ServiceError; typed as Exception to match Starlette."""
    status_by_error: dict[type[Exception], int] = {
        InvalidInputError: status.HTTP_400_BAD_REQUEST,
        UnauthorizedError: status.HTTP_401_UNAUTHORIZED,
        ForbiddenError: status.HTTP_403_FORBIDDEN,
        NotFoundError: status.HTTP_404_NOT_FOUND,
        ConflictError: status.HTTP_409_CONFLICT,
        TooManyRequestsError: status.HTTP_429_TOO_MANY_REQUESTS,
        BadGatewayError: status.HTTP_502_BAD_GATEWAY,
    }

    status_code = status_by_error.get(type(exc), status.HTTP_500_INTERNAL_SERVER_ERROR)
    if (
        status_code == status.HTTP_401_UNAUTHORIZED
        and request.method == "GET"
        and request.headers.get("sec-fetch-mode") == "navigate"
        and not request.url.path.startswith("/api/auth/")
    ):
        path = request.url.path
        if request.url.query:
            path = f"{path}?{request.url.query}"
        query = urlencode({"next": path})
        return RedirectResponse(
            f"/login?{query}", status_code=status.HTTP_303_SEE_OTHER
        )
    return JSONResponse(status_code=status_code, content={"detail": str(exc)})


async def health():
    return {"status": "ok"}


def create_app() -> FastAPI:
    application = FastAPI(
        title="Shtab Core",
        version="0.1.0",
        docs_url=None,
        openapi_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    application.include_router(auth.router)
    application.include_router(docs.router)
    application.include_router(setup.router)
    application.include_router(users.router)
    application.include_router(mcp_tokens.router)
    application.include_router(plugins.router)
    application.include_router(plugin_ui.router)
    application.add_exception_handler(ServiceError, service_error_handler)
    application.add_api_route("/api/health", health, methods=["GET"], tags=["system"])
    mount_mcp(application)
    return application


app = create_app()
