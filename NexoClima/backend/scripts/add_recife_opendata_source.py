"""
Script para cadastrar a fonte de dados do Portal de Dados Abertos do Recife.
"""
import asyncio
from sqlalchemy import text
from app.db.postgres import AsyncSessionLocal
from app.core.logging import setup_logging, get_logger

setup_logging()
logger = get_logger(__name__)


async def add_recife_opendata_source():
    """Cadastra a fonte recife_opendata no PostgreSQL."""
    async with AsyncSessionLocal() as db:
        try:
            # Inserir fonte de dados
            await db.execute(
                text("""
                    INSERT INTO data_sources (name, provider, source_type, url, update_frequency, active)
                    VALUES (
                        'recife_opendata',
                        'Portal de Dados Abertos do Recife',
                        'ckan',
                        'https://dados.recife.pe.gov.br',
                        'trimestral',
                        true
                    )
                    ON CONFLICT (name) DO UPDATE SET
                        provider = EXCLUDED.provider,
                        url = EXCLUDED.url,
                        update_frequency = EXCLUDED.update_frequency,
                        active = EXCLUDED.active
                """)
            )

            await db.commit()

            # Verificar se foi inserido
            result = await db.execute(
                text("SELECT id, name, provider FROM data_sources WHERE name = 'recife_opendata'")
            )
            source = result.fetchone()

            if source:
                logger.info(
                    f"✅ Fonte cadastrada com sucesso: {source.name}",
                    extra={"source_id": source.id, "provider": source.provider}
                )
                print("\n✅ Fonte cadastrada com sucesso!")
                print(f"   ID: {source.id}")
                print(f"   Nome: {source.name}")
                print(f"   Provider: {source.provider}\n")
            else:
                logger.error("Fonte não foi cadastrada")

        except Exception as e:
            logger.error(f"Erro ao cadastrar fonte: {e}", exc_info=True)
            await db.rollback()
            raise


if __name__ == "__main__":
    asyncio.run(add_recife_opendata_source())
