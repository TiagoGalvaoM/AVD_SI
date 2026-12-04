"""add_recife_opendata_indicators

Revision ID: 5b03c2f1e8f1
Revises: ea7fd0e0638d
Create Date: 2026-11-28 09:48:17.410638

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5b03c2f1e8f1'
down_revision: Union[str, None] = 'ea7fd0e0638d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Adicionar 12 novos indicadores de arboviroses do Portal Recife
    # Fonte: Portal de Dados Abertos do Recife

    # Conexão para executar SQL
    conn = op.get_bind()

    # Novos indicadores - Dengue
    conn.execute(sa.text("""
        INSERT INTO indicators (code, name, category, unit, description)
        VALUES
            ('dengue_casos_notificados', 'Dengue - Casos Notificados', 'epidemiology', 'cases', 'Casos notificados de dengue (Portal Recife)'),
            ('dengue_casos_confirmados', 'Dengue - Casos Confirmados', 'epidemiology', 'cases', 'Casos confirmados de dengue (Portal Recife)'),
            ('dengue_casos_descartados', 'Dengue - Casos Descartados', 'epidemiology', 'cases', 'Casos descartados de dengue (Portal Recife)'),
            ('dengue_obitos', 'Dengue - Óbitos', 'epidemiology', 'deaths', 'Óbitos por dengue (Portal Recife)')
        ON CONFLICT (code) DO NOTHING
    """))

    # Novos indicadores - Chikungunya
    conn.execute(sa.text("""
        INSERT INTO indicators (code, name, category, unit, description)
        VALUES
            ('chik_casos_notificados', 'Chikungunya - Casos Notificados', 'epidemiology', 'cases', 'Casos notificados de chikungunya (Portal Recife)'),
            ('chik_casos_confirmados', 'Chikungunya - Casos Confirmados', 'epidemiology', 'cases', 'Casos confirmados de chikungunya (Portal Recife)'),
            ('chik_casos_descartados', 'Chikungunya - Casos Descartados', 'epidemiology', 'cases', 'Casos descartados de chikungunya (Portal Recife)'),
            ('chik_obitos', 'Chikungunya - Óbitos', 'epidemiology', 'deaths', 'Óbitos por chikungunya (Portal Recife)')
        ON CONFLICT (code) DO NOTHING
    """))

    # Novos indicadores - Zika
    conn.execute(sa.text("""
        INSERT INTO indicators (code, name, category, unit, description)
        VALUES
            ('zika_casos_notificados', 'Zika - Casos Notificados', 'epidemiology', 'cases', 'Casos notificados de zika (Portal Recife)'),
            ('zika_casos_confirmados', 'Zika - Casos Confirmados', 'epidemiology', 'cases', 'Casos confirmados de zika (Portal Recife)'),
            ('zika_casos_descartados', 'Zika - Casos Descartados', 'epidemiology', 'cases', 'Casos descartados de zika (Portal Recife)'),
            ('zika_obitos', 'Zika - Óbitos', 'epidemiology', 'deaths', 'Óbitos por zika (Portal Recife)')
        ON CONFLICT (code) DO NOTHING
    """))


def downgrade() -> None:
    # Remover indicadores do Portal Recife
    conn = op.get_bind()

    conn.execute(sa.text("""
        DELETE FROM indicators
        WHERE code IN (
            'dengue_casos_notificados', 'dengue_casos_confirmados', 'dengue_casos_descartados', 'dengue_obitos',
            'chik_casos_notificados', 'chik_casos_confirmados', 'chik_casos_descartados', 'chik_obitos',
            'zika_casos_notificados', 'zika_casos_confirmados', 'zika_casos_descartados', 'zika_obitos'
        )
    """))
