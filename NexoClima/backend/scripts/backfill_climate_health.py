"""
Carga histórica para a análise Chuva × Arboviroses.

1. Cadastra as fontes `infodengue` e `open_meteo_archive` e seus indicadores.
2. Corrige registros InfoDengue antigos gravados como 'forecast' (default da migração).
3. Baixa InfoDengue (dengue, chikungunya, zika) desde START_YEAR até a SE atual.
4. Baixa chuva/temperatura/umidade diária (ERA5) desde 01/01/START_YEAR.

Idempotente: pode ser executado novamente para atualizar tudo.

Uso:  cd backend && poetry run python scripts/backfill_climate_health.py [ano_inicial]
"""
import asyncio
import os
import sys
from datetime import date

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import text
from app.db.mongodb import mongodb
from app.db.postgres import AsyncSessionLocal
from app.services.pipeline_service import PipelineService
from app.transformation.infodengue_transformer import INDICATOR_CATALOG as EPI_INDICATORS
from app.transformation.climate_archive_transformer import INDICATOR_CATALOG as CLIMATE_INDICATORS
from app.core.logging import setup_logging

setup_logging()

START_YEAR = int(sys.argv[1]) if len(sys.argv) > 1 else 2015

SOURCES = [
    (
        "infodengue",
        "InfoDengue (Fiocruz / FGV)",
        "api",
        "https://info.dengue.mat.br/api/alertcity",
        "weekly",
    ),
    (
        "open_meteo_archive",
        "Open-Meteo Historical Weather (ERA5 / ECMWF)",
        "api",
        "https://archive-api.open-meteo.com/v1/archive",
        "daily",
    ),
]


async def ensure_catalog(db) -> None:
    for name, provider, stype, url, freq in SOURCES:
        await db.execute(
            text(
                """
                INSERT INTO data_sources (name, provider, source_type, url, update_frequency, active)
                VALUES (:name, :provider, :stype, :url, :freq, true)
                ON CONFLICT (name) DO UPDATE SET provider = EXCLUDED.provider, url = EXCLUDED.url,
                    update_frequency = EXCLUDED.update_frequency, active = true
                """
            ),
            dict(name=name, provider=provider, stype=stype, url=url, freq=freq),
        )
    for code, name, category, unit in [*EPI_INDICATORS, *CLIMATE_INDICATORS]:
        await db.execute(
            text(
                """
                INSERT INTO indicators (code, name, category, unit)
                VALUES (:code, :name, :category, :unit)
                ON CONFLICT (code) DO NOTHING
                """
            ),
            dict(code=code, name=name, category=category, unit=unit),
        )
    fixed = await db.execute(
        text(
            """
            UPDATE measurements SET measurement_type = 'observed'
            WHERE measurement_type = 'forecast'
              AND source_id = (SELECT id FROM data_sources WHERE name = 'infodengue')
            """
        )
    )
    await db.commit()
    print(f"✔ catálogo ok · {fixed.rowcount} registros InfoDengue corrigidos para 'observed'")


async def main():
    await mongodb.connect()
    try:
        async with AsyncSessionLocal() as db:
            await ensure_catalog(db)
            service = PipelineService(db, mongodb.get_collection("raw_ingestions"))

            print(f"⇣ InfoDengue {START_YEAR}→hoje …")
            print("  ", await service.run_infodengue_pipeline(start_year=START_YEAR))

            print(f"⇣ Open-Meteo Archive {START_YEAR}-01-01→hoje …")
            print("  ", await service.run_climate_archive_pipeline(start=date(START_YEAR, 1, 1)))
    finally:
        await mongodb.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
