"""Endpoints para consulta de indicadores."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import Optional
from app.db.postgres import get_db
from app.domain.models import Indicator
from app.schemas.measurement import IndicatorResponse

router = APIRouter()


@router.get("/indicators", response_model=list[IndicatorResponse])
async def list_indicators(
    category: Optional[str] = Query(None, description="Categoria do indicador (meteorology, health, etc)"),
    db: AsyncSession = Depends(get_db),
):
    """Lista todos os indicadores cadastrados."""
    query = select(Indicator).order_by(Indicator.category, Indicator.name)

    if category:
        query = query.where(Indicator.category == category)

    result = await db.execute(query)
    indicators = result.scalars().all()
    return indicators
