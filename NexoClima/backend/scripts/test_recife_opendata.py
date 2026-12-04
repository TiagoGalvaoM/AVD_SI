"""
Script para testar o conector e transformer do Portal de Dados Abertos do Recife.
Busca dados de 2024 (ano com dados completos).
"""
import asyncio
import sys
sys.path.insert(0, '/Users/tiagomonteiro/NexoClima_Code/backend')

from app.ingestion.recife_opendata_connector import RecifeOpenDataConnector
from app.transformation.recife_opendata_transformer import RecifeOpenDataTransformer
from app.core.logging import setup_logging, get_logger
from app.db.postgres import AsyncSessionLocal
from sqlalchemy import text

setup_logging()
logger = get_logger(__name__)


async def test_connector():
    """Testa o conector do Recife OpenData."""
    logger.info("=" * 80)
    logger.info("TESTE DO CONECTOR RECIFE OPENDATA")
    logger.info("=" * 80)

    connector = RecifeOpenDataConnector()

    # Buscar dados de 2024 (ano completo)
    logger.info("\n📥 Buscando dados de 2024...")
    payload = await connector.fetch(year=2024, diseases=["dengue", "chikungunya", "zika"])

    # Exibir resumo
    print("\n📊 RESUMO DO FETCH:")
    print(f"   Ano: {payload.get('year')}")
    print(f"   Status HTTP: {payload.get('http_status')}")
    print(f"   Doenças: {payload.get('diseases')}")

    data = payload.get("data", {})
    for disease, disease_data in data.items():
        if "error" in disease_data:
            print(f"   ❌ {disease}: {disease_data['error']}")
        else:
            total = disease_data.get("total_records", 0)
            print(f"   ✅ {disease}: {total} registros")

    return payload


async def test_transformer(payload):
    """Testa o transformer do Recife OpenData."""
    logger.info("\n" + "=" * 80)
    logger.info("TESTE DO TRANSFORMER")
    logger.info("=" * 80)

    # Buscar IDs necessários do PostgreSQL
    async with AsyncSessionLocal() as db:
        # Buscar source_id
        result = await db.execute(
            text("SELECT id FROM data_sources WHERE name = 'recife_opendata'")
        )
        source_row = result.fetchone()
        if not source_row:
            logger.error("Fonte recife_opendata não encontrada no banco!")
            return

        source_id = source_row.id

        # Buscar indicator_ids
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

        # Buscar territory_id (Recife)
        result = await db.execute(
            text("SELECT id FROM territories WHERE code = 'recife' OR name LIKE '%Recife%'")
        )
        territory_row = result.fetchone()
        territory_id = territory_row.id if territory_row else None

        logger.info(f"\n✅ Source ID: {source_id}")
        logger.info(f"✅ Territory ID: {territory_id}")
        logger.info(f"✅ Indicators found: {len(indicator_ids)}")

    # Transformar
    transformer = RecifeOpenDataTransformer()
    measurements = transformer.transform(
        raw_payload=payload,
        source_id=source_id,
        indicator_ids=indicator_ids,
        territory_id=territory_id,
        raw_ingestion_id="test_manual_run",
    )

    # Exibir resumo
    print("\n📊 RESUMO DA TRANSFORMAÇÃO:")
    print(f"   Total de measurements: {len(measurements)}")

    # Agrupar por indicador
    by_indicator = {}
    for m in measurements:
        code = None
        for ind_code, ind_id in indicator_ids.items():
            if ind_id == m["indicator_id"]:
                code = ind_code
                break

        if code:
            by_indicator[code] = by_indicator.get(code, 0) + 1

    for code, count in sorted(by_indicator.items()):
        print(f"   {code:35} | {count:4} medições")

    # Mostrar exemplos
    print("\n📋 EXEMPLOS DE MEASUREMENTS (primeiras 3):")
    for i, m in enumerate(measurements[:3], 1):
        indicator_code = None
        for code, ind_id in indicator_ids.items():
            if ind_id == m["indicator_id"]:
                indicator_code = code
                break

        print(f"\n   {i}. {indicator_code}")
        print(f"      Valor: {m['value']} {m['unit']}")
        print(f"      Data: {m['reference_time']}")
        print(f"      Metadados: {list(m['metadata'].keys())}")

    return measurements


async def main():
    """Executa teste completo."""
    try:
        # 1. Testar conector
        payload = await test_connector()

        # 2. Testar transformer
        measurements = await test_transformer(payload)

        logger.info("\n✅ TESTE CONCLUÍDO COM SUCESSO!")
        logger.info(f"   Total de measurements geradas: {len(measurements)}")

    except Exception as e:
        logger.error(f"❌ ERRO NO TESTE: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    asyncio.run(main())
