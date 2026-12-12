"""Local passwords instead of Authentik. Existing users are kept.

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str = "0004"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "users", sa.Column("password_hash", sa.String(length=255), nullable=True)
    )
    # New accounts have no Authentik id; old ones keep theirs.
    with op.batch_alter_table("users") as users:
        users.alter_column(
            "oidc_sub", existing_type=sa.String(length=255), nullable=True
        )
    op.create_index(
        "ix_users_username_lower", "users", [sa.text("lower(username)")], unique=True
    )


def downgrade() -> None:
    op.drop_index("ix_users_username_lower", table_name="users")
    op.execute(
        "UPDATE users SET oidc_sub = 'local:' || CAST(id AS TEXT) WHERE oidc_sub IS NULL"
    )
    with op.batch_alter_table("users") as users:
        users.alter_column(
            "oidc_sub", existing_type=sa.String(length=255), nullable=False
        )
    op.drop_column("users", "password_hash")
