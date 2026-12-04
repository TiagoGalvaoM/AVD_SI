"""add_measurement_type_to_measurements

Revision ID: ea7fd0e0638d
Revises: bd9078ca83d8
Create Date: 2026-11-26 17:33:32.407589

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ea7fd0e0638d'
down_revision: Union[str, None] = 'bd9078ca83d8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Adicionar coluna measurement_type
    op.add_column(
        'measurements',
        sa.Column(
            'measurement_type',
            sa.String(20),
            nullable=False,
            server_default='forecast',  # Default temporário para registros existentes
        )
    )

    # Atualizar registros Open-Meteo existentes para 'forecast'
    op.execute("""
        UPDATE measurements
        SET measurement_type = 'forecast'
        WHERE source_id IN (
            SELECT id FROM data_sources WHERE name = 'open_meteo'
        )
    """)

    # Criar índice para otimizar queries por tipo
    op.create_index(
        'idx_measurements_measurement_type',
        'measurements',
        ['measurement_type', 'reference_time']
    )


def downgrade() -> None:
    op.drop_index('idx_measurements_measurement_type', 'measurements')
    op.drop_column('measurements', 'measurement_type')
