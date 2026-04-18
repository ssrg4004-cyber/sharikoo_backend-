"""reliability, confirmation, and trust hardening

Revision ID: 0002_reliability_confirmation_lifecycle
Revises: 0001_initial
Create Date: 2026-04-17 00:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_reliability_confirmation_lifecycle"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("cancellation_count", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("users", sa.Column("no_show_count", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("users", sa.Column("completed_rides", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("users", sa.Column("reliability_score", sa.Float(), nullable=False, server_default="100"))

    op.add_column("bookings", sa.Column("confirmation_deadline_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("bookings", sa.Column("passenger_confirmed_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("bookings", "passenger_confirmed_at")
    op.drop_column("bookings", "confirmation_deadline_at")

    op.drop_column("users", "reliability_score")
    op.drop_column("users", "completed_rides")
    op.drop_column("users", "no_show_count")
    op.drop_column("users", "cancellation_count")
