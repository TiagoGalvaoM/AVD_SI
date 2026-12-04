"""
Endpoints para análise de Canal Endêmico.
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.postgres import get_db
from app.analytics.endemic_channel import EndemicChannelAnalyzer
from typing import Optional

router = APIRouter()


@router.get("/endemic-channel")
async def get_endemic_channel(
    disease: str = Query("dengue", description="Doença: dengue, chikungunya, zika"),
    metric: str = Query(
        "casos_notificados",
        description="Métrica: casos_notificados, casos_confirmados",
    ),
    start_year: int = Query(2014, description="Ano inicial do histórico"),
    end_year: Optional[int] = Query(
        None, description="Ano final do histórico (None = ano anterior ao atual)"
    ),
    current_year: Optional[int] = Query(
        None, description="Ano atual para comparação (None = ano corrente)"
    ),
    db: AsyncSession = Depends(get_db),
):
    """
    Retorna o Canal Endêmico calculado para uma doença.

    O Canal Endêmico mostra os limites históricos de casos esperados por semana
    epidemiológica, usando percentis (P25, P50, P75, P90) calculados a partir
    de dados históricos.

    Returns:
        - endemic_bands: Faixas do canal endêmico (percentis por semana)
        - current_year_data: Dados do ano atual com classificação de risco
    """
    analyzer = EndemicChannelAnalyzer()

    result = await analyzer.calculate_endemic_channel(
        db=db,
        disease=disease,
        metric=metric,
        start_year=start_year,
        end_year=end_year,
        current_year=current_year,
    )

    return result
