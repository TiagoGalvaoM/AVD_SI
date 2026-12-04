"""Endpoints para consulta de territórios."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import Optional
from app.db.postgres import get_db
from app.domain.models import Territory
from app.schemas.measurement import TerritoryResponse

router = APIRouter()


@router.get("/territories", response_model=list[TerritoryResponse])
async def list_territories(
    type: Optional[str] = Query(None, description="Tipo de território (city, neighborhood, etc)"),
    db: AsyncSession = Depends(get_db),
):
    """Lista todos os territórios cadastrados."""
    query = select(Territory).order_by(Territory.name)

    if type:
        query = query.where(Territory.type == type)

    result = await db.execute(query)
    territories = result.scalars().all()
    return territories
