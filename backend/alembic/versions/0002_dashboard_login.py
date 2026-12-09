"""Dashboard sign-in.

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa

from alembic import op
from app.models import UTCDateTime

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "dashboard_login",
        sa.Column("username", sa.String(60), primary_key=True),
        sa.Column("password_hash", sa.String(300), nullable=False),
        sa.Column("created_at", UTCDateTime(), nullable=False),
    )
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE dashboard_login ENABLE ROW LEVEL SECURITY")
        op.execute("REVOKE ALL ON dashboard_login FROM anon, authenticated")


def downgrade() -> None:
    op.drop_table("dashboard_login")
