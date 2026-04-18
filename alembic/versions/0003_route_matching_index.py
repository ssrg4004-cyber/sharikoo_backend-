"""route matching index

Revision ID: 0003_route_matching_index
Revises: 0002_reliability_confirmation_lifecycle
Create Date: 2026-04-17 00:30:00.000000
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0003_route_matching_index"
down_revision: Union[str, None] = "0002_reliability_confirmation_lifecycle"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE INDEX IF NOT EXISTS ix_rides_route_geom ON rides USING GIST (route_geometry)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_rides_route_geom")
