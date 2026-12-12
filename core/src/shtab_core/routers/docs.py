"""Swagger UI and the OpenAPI schema, for admins only."""

from fastapi import APIRouter, Request
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse, JSONResponse

from shtab_core.dependencies import AdminUser

OPENAPI = "/api/openapi.json"

router = APIRouter(include_in_schema=False)


@router.get("/api/docs")
async def docs(_: AdminUser) -> HTMLResponse:
    return get_swagger_ui_html(openapi_url=OPENAPI, title="Shtab API")


@router.get(OPENAPI)
async def openapi(_: AdminUser, request: Request) -> JSONResponse:
    return JSONResponse(request.app.openapi())
