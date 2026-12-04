"""
Script para marcar classificações existentes como experimentais.
Atualiza metadados para incluir avisos de validação.
"""
import asyncio
from app.db.postgres import AsyncSessionLocal
from sqlalchemy import text, update
from app.domain.models import Classification
from app.core.logging import get_logger

logger = get_logger(__name__)


async def update_classifications():
    """Atualiza classificações existentes com metadados experimentais."""
    async with AsyncSessionLocal() as db:
        # Buscar todas as classificações
        result = await db.execute(
            text("SELECT id, metadata, classification_type FROM classifications")
        )
        classifications = result.fetchall()

        logger.info(f"Found {len(classifications)} classifications to update")

        updated = 0
        for cls in classifications:
            # Atualizar metadados
            metadata = cls.metadata or {}
            metadata.update({
                "rule_source": "placeholder",
                "validated": False,
                "warning": "Critérios experimentais - não validados tecnicamente",
            })

            # Atualizar no banco
            await db.execute(
                update(Classification)
                .where(Classification.id == cls.id)
                .values(
                    metadata=metadata,
                    rule_version="experimental-v1",
                )
            )
            updated += 1

            if updated % 10 == 0:
                logger.info(f"Updated {updated} classifications...")

        await db.commit()
        logger.info(f"✅ Updated {updated} classifications as experimental")


if __name__ == "__main__":
    logger.info("Starting classification metadata update...")
    asyncio.run(update_classifications())
    logger.info("Done!")
