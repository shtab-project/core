"""Login by username and password, accepting an invite, token refresh, logout."""

from fastapi import APIRouter, Request, Response, status

from shtab_core.config import settings
from shtab_core.constants import (
    ACCESS_COOKIE,
    REFRESH_COOKIE,
    REFRESH_COOKIE_PATH,
)
from shtab_core.dependencies import Auth
from shtab_core.exceptions import InvalidInputError, UnauthorizedError
from shtab_core.invites import Invites
from shtab_core.login_throttle import Throttle
from shtab_core.models import User
from shtab_core.schemas import LoginIn, PasswordIn, UserOut
from shtab_core.sessions import Sessions
from shtab_core.tokens import ACCESS_TTL, REFRESH_TTL, issue_pair

router = APIRouter(prefix="/api/auth", tags=["auth"])


def start_session(response: Response, user: User) -> None:
    tokens = issue_pair(user.id)
    response.set_cookie(
        ACCESS_COOKIE,
        tokens.access_token,
        max_age=int(ACCESS_TTL.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=settings.secure_cookies,
        path="/",
    )
    response.set_cookie(
        REFRESH_COOKIE,
        tokens.refresh_token,
        max_age=int(REFRESH_TTL.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=settings.secure_cookies,
        path=REFRESH_COOKIE_PATH,
    )


@router.post("/login", response_model=UserOut, summary="Log in")
async def login(body: LoginIn, response: Response, auth: Auth, throttle: Throttle):
    """Five wrong passwords for one username lock it for 15 minutes.

    Sets the access (15 minutes) and refresh (7 days) token cookies.
    """
    await throttle.check(body.username)
    try:
        user = await auth.login(body.username, body.password)
    except UnauthorizedError:
        await throttle.fail(body.username)
        raise

    await throttle.reset(body.username)
    start_session(response, user)
    return user


@router.post(
    "/password",
    response_model=UserOut,
    summary="Set the password from an invite link and log in",
)
async def set_password(
    body: PasswordIn,
    response: Response,
    auth: Auth,
    sessions: Sessions,
    invites: Invites,
):
    """The invite works once. Old tokens of the user end: this may be a reset."""
    user_id = await invites.consume(body.token)
    if not user_id:
        raise InvalidInputError("Invalid or expired invite")

    user = await auth.set_password(user_id, body.password)
    await sessions.revoke_user(user.id)
    start_session(response, user)
    return user


@router.post(
    "/refresh",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Get a new token pair from the refresh cookie (it works once)",
)
async def refresh(
    request: Request, response: Response, auth: Auth, sessions: Sessions
) -> None:
    token = request.cookies.get(REFRESH_COOKIE)
    if not token:
        raise UnauthorizedError("Refresh token is required")

    payload = await sessions.authenticate(token, "refresh")
    user = await auth.current_user(payload.user_id)
    # A refresh token works once: a stolen copy dies as soon as the owner refreshes.
    await sessions.revoke(payload)
    start_session(response, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Log out")
async def logout(request: Request, response: Response, sessions: Sessions) -> None:
    await sessions.logout(
        request.cookies.get(ACCESS_COOKIE), request.cookies.get(REFRESH_COOKIE)
    )
    response.delete_cookie(ACCESS_COOKIE, path="/")
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_COOKIE_PATH)
