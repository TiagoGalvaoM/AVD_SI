"""add forecast_log (registro de previsões)

Revision ID: c7f1e2a9b4d3
Revises: 5b03c2f1e8f1
Create Date: 2026-12-03 17:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "c7f1e2a9b4d3"
down_revision: Union[str, None] = "5b03c2f1e8f1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "forecast_log",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("disease", sa.String(30), nullable=False),
        sa.Column("origin_week", sa.Date(), nullable=False),
        sa.Column("target_week", sa.Date(), nullable=False),
        sa.Column("horizon", sa.Integer(), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("mode", sa.String(20), nullable=False),
        sa.Column("variant", sa.String(10), nullable=False),
        sa.Column("cases", sa.Float(), nullable=False),
        sa.Column("lower", sa.Float()),
        sa.Column("upper", sa.Float()),
        sa.Column("risk", sa.String(20)),
        sa.Column("endemic_q1", sa.Float()),
        sa.Column("endemic_q2", sa.Float()),
        sa.Column("endemic_q3", sa.Float()),
        sa.Column("rain_mm", sa.Float()),
        sa.Column("payload", postgresql.JSONB()),
        sa.UniqueConstraint("disease", "origin_week", "target_week", name="uq_forecast_log_issue"),
    )
    op.create_index("idx_forecast_log_target", "forecast_log", ["disease", "target_week"])


def downgrade() -> None:
    op.drop_index("idx_forecast_log_target", table_name="forecast_log")
    op.drop_table("forecast_log")
