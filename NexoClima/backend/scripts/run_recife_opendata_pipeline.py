"""
Script para executar pipeline completo do Portal de Dados Abertos do Recife.
Busca dados de 2024 e 2025 e insere no PostgreSQL.
"""
import asyncio
import sys
sys.path.insert(0, '/Users/tiagomonteiro/NexoClima_Code/backend')

from app.ingestion.recife_opendata_connector import RecifeOpenDataConnector
from app.transformation.recife_opendata_transformer import RecifeOpenDataTransformer
from app.db.postgres import AsyncSessionLocal
from app.db.mongodb import mongodb
from app.core.logging import setup_logging, get_logger
from sqlalchemy import text
from datetime import datetime
import hashlib
import json

setup_logging()
logger = get_logger(__name__)


async def run_pipeline(year: int):
    """
    Executa pipeline completo para um ano específico.

    Args:
        year: Ano dos dados (2024 ou 2025)
    """
    logger.info("=" * 80)
    logger.info(f"PIPELINE RECIFE OPENDATA - ANO {year}")
    logger.info("=" * 80)

    # 1. Conectar MongoDB
    await mongodb.connect()

    # 2. Buscar dados
    connector = RecifeOpenDataConnector()
    logger.info(f"\n📥 Buscando dados de {year}...")

    payload = await connector.fetch(year=year, diseases=["dengue", "chikungunya", "zika"])

    if payload.get("http_status") != 200:
        logger.error(f"Erro ao buscar dados: {payload}")
        return

    # Resumo do fetch
    data = payload.get("data", {})
    for disease, disease_data in data.items():
        if "error" not in disease_data:
            total = disease_data.get("total_records", 0)
            logger.info(f"   ✅ {disease}: {total} registros")

    # 3. Salvar metadados no MongoDB RAW (sem CSV completo - muito grande)
    logger.info("\n💾 Salvando metadados no MongoDB...")

    # Criar payload reduzido (sem records completos)
    payload_meta = {
        "package_id": payload.get("package_id"),
        "year": payload.get("year"),
        "diseases": payload.get("diseases"),
        "http_status": payload.get("http_status"),
        "data_summary": {
            disease: {
                "resource_id": data.get("resource_id"),
                "resource_name": data.get("resource_name"),
                "url": data.get("url"),
                "total_records": data.get("total_records"),
            }
            for disease, data in data.items()
            if "error" not in data
        }
    }

    # Calcular hash dos metadados
    payload_str = json.dumps(payload_meta, sort_keys=True, default=str)
    payload_hash = hashlib.sha256(payload_str.encode()).hexdigest()

    # Verificar se já existe
    raw_collection = mongodb.db["raw_ingestions"]
    existing = await raw_collection.find_one({"payload_hash": payload_hash})

    if existing:
        logger.info(f"   ⚠️  Pipeline já executado para {year} (hash: {payload_hash[:8]})")
        raw_ingestion_id = str(existing["_id"])
    else:
        raw_doc = {
            "source": "recife_opendata",
            "collected_at": datetime.utcnow(),
            "payload_metadata": payload_meta,
            "payload_hash": payload_hash,
        }
        result = await raw_collection.insert_one(raw_doc)
        raw_ingestion_id = str(result.inserted_id)
        logger.info(f"   ✅ Metadados salvos no MongoDB (ID: {raw_ingestion_id})")

    # 4. Transformar
    async with AsyncSessionLocal() as db:
        # Buscar IDs necessários
        result = await db.execute(
            text("SELECT id FROM data_sources WHERE name = 'recife_opendata'")
        )
        source_row = result.fetchone()
        source_id = source_row.id

        result = await db.execute(
            text("""
                SELECT code, id FROM indicators
                WHERE code LIKE '%casos_notificados%'
                   OR code LIKE '%casos_confirmados%'
                   OR code LIKE '%casos_descartados%'
                   OR code LIKE '%obitos%'
            """)
        )
        indicator_ids = {row.code: row.id for row in result.fetchall()}

        result = await db.execute(
            text("SELECT id FROM territories WHERE code = 'recife' OR name LIKE '%Recife%'")
        )
        territory_row = result.fetchone()
        territory_id = territory_row.id if territory_row else None

        logger.info("\n🔄 Transformando dados...")
        logger.info(f"   Source ID: {source_id}")
        logger.info(f"   Territory ID: {territory_id}")
        logger.info(f"   Indicators: {len(indicator_ids)}")

        # Transformar
        transformer = RecifeOpenDataTransformer()
        measurements = transformer.transform(
            raw_payload=payload,
            source_id=source_id,
            indicator_ids=indicator_ids,
            territory_id=territory_id,
            raw_ingestion_id=raw_ingestion_id,
        )

        logger.info(f"   ✅ {len(measurements)} measurements geradas")

        # 5. Inserir no PostgreSQL
        logger.info("\n💾 Inserindo no PostgreSQL...")

        # UPSERT em lote: reprocessar o mesmo ano atualiza os valores
        from app.services.pipeline_service import PipelineService

        inserted_count = await PipelineService(db, None)._upsert_measurements(measurements)
        skipped_count = 0

        logger.info(f"   ✅ Inseridas: {inserted_count}")
        logger.info(f"   ⚠️  Puladas (duplicatas): {skipped_count}")

        # 6. Registrar pipeline run
        await db.execute(
            text("""
                INSERT INTO pipeline_runs (
                    id, source_id, started_at, finished_at, status,
                    processed_records, error_message
                )
                VALUES (
                    gen_random_uuid(), :source_id, :started_at, :finished_at, 'success',
                    :processed_records, NULL
                )
            """),
            {
                "source_id": source_id,
                "started_at": datetime.utcnow(),
                "finished_at": datetime.utcnow(),
                "processed_records": inserted_count,
            }
        )
        await db.commit()

        logger.info("\n✅ PIPELINE CONCLUÍDO!")
        logger.info(f"   Ano: {year}")
        logger.info(f"   Measurements inseridas: {inserted_count}")

    await mongodb.disconnect()


async def main():
    """Executa pipeline para 2024 e 2025."""
    try:
        # Executar para 2024
        await run_pipeline(2024)

        # Executar para 2025
        await run_pipeline(2025)

        logger.info(f"\n{'=' * 80}")
        logger.info("✅ PIPELINE COMPLETO FINALIZADO!")
        logger.info(f"{'=' * 80}")

    except Exception as e:
        logger.error(f"❌ ERRO NO PIPELINE: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    asyncio.run(main())
