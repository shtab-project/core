import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.exc import IntegrityError

from shtab_core.exceptions import ConflictError, NotFoundError
from shtab_core.services.projects import ProjectService
from shtab_core.services.setup import SetupService
from shtab_core.services.users import UserService


async def create_user(uow, username="alice"):
    async with uow.transaction():
        user = await uow.users.create(username, username)

    return user


async def test_setup_conflict_does_not_grant_roles(uow):
    alice = await create_user(uow, "alice")
    await SetupService(uow).setup("Org", alice)
    bob = await create_user(uow, "bob")
    bob_id = bob.id
    with pytest.raises(ConflictError):
        await SetupService(uow).setup("Other", bob)
    bob = await uow.users.get(bob_id)
    assert not bob.is_admin and not bob.is_trusted


async def test_setup_failed_commit_rolls_back_organization_and_roles(uow, monkeypatch):
    user = await create_user(uow, "alice")
    user_id = user.id

    async def failed_commit():
        # Fail after the write but before the shared transaction ends.
        await uow.flush()
        raise IntegrityError("setup", {}, Exception("conflicting setup"))

    monkeypatch.setattr(uow.users.session, "commit", failed_commit)
    with pytest.raises(ConflictError):
        await SetupService(uow).setup("Org", user)
    assert await uow.organizations.get() is None
    reloaded = await uow.users.get(user_id)
    assert not reloaded.is_admin and not reloaded.is_trusted


async def test_last_admin_cannot_be_removed(uow):
    user = await create_user(uow, "alice")
    await SetupService(uow).setup("Org", user)
    user_id = user.id
    with pytest.raises(ConflictError):
        await UserService(uow).update_roles(user_id, is_admin=False)
    user = await uow.users.get(user_id)
    assert user.is_admin
    with pytest.raises(NotFoundError):
        await UserService(uow).update_roles(uuid.uuid4(), is_admin=True)


async def test_projects_commit_changes_and_membership(uow):
    user = await create_user(uow, "alice")
    projects = ProjectService(uow)
    project = await projects.create("Project")
    assert project.id.version == 7
    assert await projects.add_member(project.id, user.id)
    assert not await projects.add_member(project.id, user.id)
    assert await projects.list_for_user(user.id) == [project]
    # Check that the generated updated_at is loaded after UPDATE.
    project.updated_at = datetime(2000, 1, 1, tzinfo=UTC)
    await uow.flush()
    await projects.update(project.id, name="Updated")
    assert project.updated_at.year > 2000
    assert await projects.remove_member(project.id, user.id)
    assert not await projects.remove_member(project.id, user.id)
    assert await projects.list_for_user(user.id) == []
    await projects.delete(project.id)
    assert await projects.list() == []


async def test_project_membership_requires_existing_objects(uow):
    projects = ProjectService(uow)
    with pytest.raises(NotFoundError, match="Project"):
        await projects.add_member(uuid.uuid4(), uuid.uuid4())
    project = await projects.create("Project")
    with pytest.raises(NotFoundError, match="User"):
        await projects.add_member(project.id, uuid.uuid4())
