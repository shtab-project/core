import uuid

from fastapi import APIRouter, status

from shtab_core.dependencies import AdminUser, CurrentUser, Users
from shtab_core.invites import Invites, invite_url
from shtab_core.mcp_auth import McpTokens
from shtab_core.models import User
from shtab_core.schemas import (
    InviteOut,
    Me,
    OrganizationOut,
    UserCreate,
    UserOut,
    UserUpdate,
)
from shtab_core.sessions import Sessions

router = APIRouter(prefix="/api", tags=["users"])


@router.get("/me", response_model=Me, summary="Current user")
async def me(user: CurrentUser, users: Users):
    organization = await users.get_organization()
    return Me(
        user=UserOut.model_validate(user),
        organization=OrganizationOut.model_validate(organization)
        if organization
        else None,
    )


@router.get("/users", response_model=list[UserOut], summary="All users (admin)")
async def list_users(_: AdminUser, users: Users):
    return await users.list()


async def issue_invite(user: User, invites: Invites) -> InviteOut:
    token = await invites.create(user.id)
    return InviteOut(
        user=UserOut.model_validate(user), token=token, url=invite_url(token)
    )


@router.post(
    "/users",
    response_model=InviteOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create an account and its invite link (admin)",
    description="The account has no password. Give the person the `url`: "
    "they open it and set the password themselves.",
)
async def create_user(body: UserCreate, _: AdminUser, users: Users, invites: Invites):
    user = await users.create(body.username, body.name, body.email)
    return await issue_invite(user, invites)


@router.post(
    "/users/{user_id}/invite",
    response_model=InviteOut,
    summary="New invite link: first password or a reset (admin)",
)
async def invite_user(user_id: uuid.UUID, _: AdminUser, users: Users, invites: Invites):
    return await issue_invite(await users.get(user_id), invites)


@router.patch(
    "/users/{user_id}",
    response_model=UserOut,
    summary="User roles and access (admin)",
    description="`is_active: false` disables the account: login is blocked "
    "and all of the user's sessions and MCP tokens are revoked.",
)
async def update_user(
    user_id: uuid.UUID,
    body: UserUpdate,
    admin: AdminUser,
    users: Users,
    sessions: Sessions,
    tokens: McpTokens,
):
    user = await users.update_roles(
        user_id,
        is_admin=body.is_admin,
        is_trusted=body.is_trusted,
        is_active=body.is_active,
        actor_id=admin.id,
    )
    if not user.is_active:
        await sessions.revoke_user(user.id)
        await tokens.revoke_user(user.id)
    return user
