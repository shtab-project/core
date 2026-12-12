"""Create an account if it doesn't exist and print a one-time link to set its password.

For the first admin and for accounts that have no password yet:
    python core/scripts/invite.py USERNAME [--name NAME]
"""

import argparse
import asyncio

from shtab_core.db import get_session_factory
from shtab_core.invites import get_invites, invite_url
from shtab_core.services.users import UserService
from shtab_core.sessions import redis
from shtab_core.uow import UnitOfWork


async def invite(username: str, name: str) -> str:
    async with UnitOfWork(get_session_factory()) as uow:
        user = await uow.users.get_by_username(username)
        user = user or await UserService(uow).create(username, name or username)
        token = await get_invites().create(user.id)

    await redis.aclose()
    return invite_url(token)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("username")
    parser.add_argument("--name", default="", help="display name for a new account")
    args = parser.parse_args()
    print(asyncio.run(invite(args.username, args.name)))


if __name__ == "__main__":
    main()
