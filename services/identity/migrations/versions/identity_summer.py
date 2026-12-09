"""identity_summer

Revision ID: identity_summer
Revises: identity_core
"""

import sqlalchemy as sa
from alembic import op

revision = "identity_summer"
down_revision = "identity_core"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("sign_in_link", sa.Column("signup_id", sa.Uuid(), nullable=True))


def downgrade() -> None:
    op.drop_column("sign_in_link", "signup_id")
