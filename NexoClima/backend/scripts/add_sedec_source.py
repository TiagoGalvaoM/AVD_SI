"""
Script para adicionar fonte SEDEC e indicadores relacionados.
"""
import asyncio
from app.db.postgres import AsyncSessionLocal
from app.domain.models import DataSource, Indicator
from sqlalchemy import select


async def add_sedec_source():
    """Adiciona fonte SEDEC e indicadores de risco."""
    async with AsyncSessionLocal() as db:
        # 1. Verificar se fonte já existe
        result = await db.execute(
            select(DataSource).where(DataSource.name == "sedec")
        )
        source = result.scalar_one_or_none()

        if source:
            print(f"✅ Fonte SEDEC já existe (ID: {source.id})")
        else:
            # Criar fonte
            source = DataSource(
                name="sedec",
                provider="Secretaria de Defesa Civil do Recife - Portal de Dados Abertos",
                source_type="api",
                url="https://dados.recife.pe.gov.br/dataset/registro-de-atendimentos-da-defesa-civil",
                update_frequency="daily",
                active=True
            )
            db.add(source)
            await db.commit()
            await db.refresh(source)
            print(f"✅ Fonte SEDEC criada (ID: {source.id})")

        # 2. Criar indicadores
        indicators = [
            {
                "code": "sedec_atendimentos_total",
                "name": "SEDEC - Atendimentos Totais",
                "description": "Total de atendimentos da Defesa Civil por dia",
                "unit": "atendimentos",
                "category": "civil_defense",
            },
            {
                "code": "sedec_areas_risco_r2",
                "name": "SEDEC - Áreas de Risco R2 (Baixo)",
                "description": "Atendimentos em áreas de risco R2 (Risco Baixo)",
                "unit": "ocorrências",
                "category": "civil_defense",
            },
            {
                "code": "sedec_areas_risco_r3",
                "name": "SEDEC - Áreas de Risco R3 (Médio)",
                "description": "Atendimentos em áreas de risco R3 (Risco Médio)",
                "unit": "ocorrências",
                "category": "civil_defense",
            },
            {
                "code": "sedec_areas_risco_r4",
                "name": "SEDEC - Áreas de Risco R4 (Alto)",
                "description": "Atendimentos em áreas de risco R4 (Risco Alto)",
                "unit": "ocorrências",
                "category": "civil_defense",
            },
            {
                "code": "sedec_atendimentos_bairro",
                "name": "SEDEC - Atendimentos por Bairro",
                "description": "Atendimentos da Defesa Civil agregados por bairro (mensal)",
                "unit": "atendimentos",
                "category": "civil_defense",
            },
            {
                "code": "sedec_atendimentos_regional",
                "name": "SEDEC - Atendimentos por Regional",
                "description": "Atendimentos da Defesa Civil agregados por regional administrativa (mensal)",
                "unit": "atendimentos",
                "category": "civil_defense",
            },
        ]

        for ind_data in indicators:
            result = await db.execute(
                select(Indicator).where(Indicator.code == ind_data["code"])
            )
            indicator = result.scalar_one_or_none()

            if indicator:
                print(f"⏭️  Indicador já existe: {ind_data['code']}")
            else:
                indicator = Indicator(**ind_data)
                db.add(indicator)
                print(f"✅ Indicador criado: {ind_data['code']}")

        await db.commit()
        print("\n✅ Fonte SEDEC e indicadores configurados com sucesso!")


if __name__ == "__main__":
    asyncio.run(add_sedec_source())
