"""
Script para adicionar fonte APAC e indicadores de chuva observada.
Executar após seed inicial.
"""
import asyncio
import sys
import os

# Adiciona diretório pai ao path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.postgres import AsyncSessionLocal
from app.domain.models import DataSource, Indicator
from app.core.logging import setup_logging, get_logger

setup_logging()
logger = get_logger(__name__)


async def add_apac_source(db: AsyncSession):
    """Adiciona fonte de dados APAC se não existir."""
    # Verificar se já existe
    result = await db.execute(select(DataSource).where(DataSource.name == "apac"))
    existing = result.scalar_one_or_none()

    if existing:
        logger.info(f"APAC data source already exists (id={existing.id})")
        return existing

    # Criar nova fonte
    source = DataSource(
        name="apac",
        provider="APAC - Agência Pernambucana de Águas e Clima",
        source_type="api",
        url="https://geoportal.apac.pe.gov.br/server/rest/services/met_monitoramento_chuvas_pe/MapServer",
        update_frequency="hourly",
        active=True,
    )

    db.add(source)
    await db.commit()
    await db.refresh(source)

    logger.info(f"Created APAC data source (id={source.id})")
    return source


async def add_apac_indicators(db: AsyncSession):
    """Adiciona indicadores de chuva observada APAC."""
    indicators_data = [
        {
            "code": "rain_1h_obs",
            "name": "Chuva Acumulada 1h (Observada)",
            "category": "meteorology",
            "unit": "mm",
            "description": "Precipitação acumulada em 1 hora - dados observados APAC",
        },
        {
            "code": "rain_3h_obs",
            "name": "Chuva Acumulada 3h (Observada)",
            "category": "meteorology",
            "unit": "mm",
            "description": "Precipitação acumulada em 3 horas - dados observados APAC",
        },
        {
            "code": "rain_6h_obs",
            "name": "Chuva Acumulada 6h (Observada)",
            "category": "meteorology",
            "unit": "mm",
            "description": "Precipitação acumulada em 6 horas - dados observados APAC",
        },
        {
            "code": "rain_12h_obs",
            "name": "Chuva Acumulada 12h (Observada)",
            "category": "meteorology",
            "unit": "mm",
            "description": "Precipitação acumulada em 12 horas - dados observados APAC",
        },
        {
            "code": "rain_24h_obs",
            "name": "Chuva Acumulada 24h (Observada)",
            "category": "meteorology",
            "unit": "mm",
            "description": "Precipitação acumulada em 24 horas - dados observados APAC",
        },
        {
            "code": "rain_48h_obs",
            "name": "Chuva Acumulada 48h (Observada)",
            "category": "meteorology",
            "unit": "mm",
            "description": "Precipitação acumulada em 48 horas - dados observados APAC",
        },
        {
            "code": "rain_72h_obs",
            "name": "Chuva Acumulada 72h (Observada)",
            "category": "meteorology",
            "unit": "mm",
            "description": "Precipitação acumulada em 72 horas - dados observados APAC",
        },
    ]

    created_count = 0
    existing_count = 0

    for ind_data in indicators_data:
        # Verificar se já existe
        result = await db.execute(
            select(Indicator).where(Indicator.code == ind_data["code"])
        )
        existing = result.scalar_one_or_none()

        if existing:
            logger.info(f"Indicator {ind_data['code']} already exists (id={existing.id})")
            existing_count += 1
            continue

        # Criar novo indicador
        indicator = Indicator(**ind_data)
        db.add(indicator)
        created_count += 1

    await db.commit()

    logger.info(
        f"APAC indicators: {created_count} created, {existing_count} already existed"
    )


async def main():
    """Adiciona fonte APAC e indicadores."""
    logger.info("Adding APAC data source and indicators...")

    async with AsyncSessionLocal() as db:
        try:
            await add_apac_source(db)
            await add_apac_indicators(db)

            logger.info("APAC setup completed successfully!")

        except Exception as e:
            logger.error(f"Setup failed: {e}", exc_info=True)
            await db.rollback()
            raise


if __name__ == "__main__":
    asyncio.run(main())
