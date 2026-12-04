"""
Script para testar o pipeline SEDEC e processar dados de 2024.
"""
import asyncio
from app.ingestion.sedec_connector import SEDECConnector
from app.db.postgres import AsyncSessionLocal
from app.domain.models import DataSource, Indicator, Measurement
from sqlalchemy import select
from datetime import datetime


async def test_sedec_pipeline():
    """Testa o connector SEDEC e processa dados de 2024."""

    print("=" * 80)
    print("🚀 TESTANDO PIPELINE SEDEC")
    print("=" * 80)

    # 1. Buscar dados
    connector = SEDECConnector()
    print("\n📡 Buscando dados SEDEC 2024...")

    try:
        raw_data = await connector.fetch(year=2024)
        print("✅ Dados baixados com sucesso!")
        print(f"   Total de registros: {raw_data['total_records']}")
        print(f"   Colunas: {len(raw_data['columns'])}")
        print(f"   Fetched at: {raw_data['fetched_at']}")

        # 2. Transformar dados
        print("\n🔄 Transformando dados...")
        measurements = connector.transform(raw_data)
        print("✅ Transformação concluída!")
        print(f"   Total de medições geradas: {len(measurements)}")

        # Mostrar amostra por indicador
        from collections import Counter
        indicator_counts = Counter([m['indicator_code'] for m in measurements])
        print("\n📊 Medições por indicador:")
        for indicator, count in indicator_counts.most_common():
            print(f"   {indicator:35} | {count:5} medições")

        # 3. Salvar no banco
        print("\n💾 Salvando no PostgreSQL...")
        async with AsyncSessionLocal() as db:
            # Buscar source_id e indicator_ids
            source_result = await db.execute(
                select(DataSource).where(DataSource.name == "sedec")
            )
            source = source_result.scalar_one()

            # Buscar todos os indicadores SEDEC
            indicator_result = await db.execute(
                select(Indicator).where(Indicator.code.like("sedec_%"))
            )
            indicators = {ind.code: ind.id for ind in indicator_result.scalars().all()}

            # Inserir medições
            saved_count = 0
            collected_at = datetime.utcnow()  # Timestamp de coleta

            for m_data in measurements:
                indicator_code = m_data['indicator_code']

                if indicator_code not in indicators:
                    print(f"⚠️  Indicador não encontrado: {indicator_code}")
                    continue

                measurement = Measurement(
                    source_id=source.id,
                    indicator_id=indicators[indicator_code],
                    value=m_data['value'],
                    unit=m_data['unit'],
                    reference_time=m_data['reference_time'],
                    collected_at=collected_at,
                    metadata=m_data.get('metadata', {})
                )
                db.add(measurement)
                saved_count += 1

                # Commit a cada 1000 medições para evitar timeout
                if saved_count % 1000 == 0:
                    await db.commit()
                    print(f"   💾 {saved_count}/{len(measurements)} salvas...")

            await db.commit()
            print("\n✅ Pipeline SEDEC concluído!")
            print(f"   Total de medições salvas: {saved_count}")

        # 4. Verificar dados salvos
        print("\n🔍 Verificando dados salvos...")
        async with AsyncSessionLocal() as db:
            for indicator_code in indicators.keys():
                result = await db.execute(
                    select(Measurement).where(
                        Measurement.indicator_id == indicators[indicator_code]
                    ).limit(1)
                )
                sample = result.scalar_one_or_none()
                if sample:
                    print(f"   ✅ {indicator_code}: {sample.value} {sample.unit} em {sample.reference_time.date()}")

        print("\n" + "=" * 80)
        print("🎉 PIPELINE SEDEC EXECUTADO COM SUCESSO!")
        print("=" * 80)

    except Exception as e:
        print(f"\n❌ Erro no pipeline: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(test_sedec_pipeline())
