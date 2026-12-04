"""
Endpoints de API para Análise de Correlação.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional
from datetime import datetime, timedelta
from app.db.postgres import get_db
from app.services.correlation_service import CorrelationService
from app.core.logging import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/correlation", tags=["correlation"])


@router.get("/cross-correlation")
async def calculate_cross_correlation(
    climate_indicator: str = Query(..., description="Código do indicador climático (ex: precipitation, temp_2m)"),
    health_indicator: str = Query(..., description="Código do indicador de saúde (ex: dengue_casos_est)"),
    start_date: Optional[str] = Query(None, description="Data inicial (ISO 8601)"),
    end_date: Optional[str] = Query(None, description="Data final (ISO 8601)"),
    max_lag_days: int = Query(30, description="Máximo de dias de lag a considerar"),
    db: AsyncSession = Depends(get_db),
):
    """
    Calcula correlação cruzada entre um indicador climático e um epidemiológico.

    Retorna:
    - Coeficiente de correlação de Pearson
    - Valor-p (significância estatística)
    - Lag ótimo (defasagem em dias com maior correlação)
    - Série temporal completa de correlação cruzada
    - Interpretação dos resultados
    """
    # Parse dates
    if start_date:
        start = datetime.fromisoformat(start_date.replace("Z", "+00:00"))
    else:
        start = datetime.utcnow() - timedelta(days=90)  # Padrão: 90 dias atrás

    if end_date:
        end = datetime.fromisoformat(end_date.replace("Z", "+00:00"))
    else:
        end = datetime.utcnow()

    service = CorrelationService(db)

    try:
        result = await service.calculate_cross_correlation(
            climate_indicator=climate_indicator,
            health_indicator=health_indicator,
            start_date=start,
            end_date=end,
            max_lag_days=max_lag_days,
        )

        return result

    except Exception as e:
        logger.error(f"Error calculating cross-correlation: {e}")
        raise HTTPException(status_code=500, detail=f"Error calculating correlation: {str(e)}")


@router.get("/multiple")
async def calculate_multiple_correlations(
    start_date: Optional[str] = Query(None, description="Data inicial (ISO 8601)"),
    end_date: Optional[str] = Query(None, description="Data final (ISO 8601)"),
    max_lag_days: int = Query(30, description="Máximo de dias de lag"),
    db: AsyncSession = Depends(get_db),
):
    """
    Calcula correlações para múltiplas combinações de indicadores:
    - Precipitação × Dengue/Chikungunya/Zika
    - Temperatura × Dengue
    - Umidade × Dengue

    Retorna análise consolidada de todas as correlações.
    """
    # Parse dates
    if start_date:
        start = datetime.fromisoformat(start_date.replace("Z", "+00:00"))
    else:
        start = datetime.utcnow() - timedelta(days=180)  # Padrão: 6 meses

    if end_date:
        end = datetime.fromisoformat(end_date.replace("Z", "+00:00"))
    else:
        end = datetime.utcnow()

    service = CorrelationService(db)

    try:
        result = await service.calculate_multiple_correlations(
            start_date=start, end_date=end, max_lag_days=max_lag_days
        )

        return result

    except Exception as e:
        logger.error(f"Error calculating multiple correlations: {e}")
        raise HTTPException(status_code=500, detail=f"Error calculating correlations: {str(e)}")


@router.get("/summary")
async def get_correlation_summary(
    days_back: int = Query(90, description="Número de dias para trás a considerar"),
    db: AsyncSession = Depends(get_db),
):
    """
    Retorna resumo executivo das correlações mais recentes.

    Útil para dashboard - mostra as correlações mais relevantes
    no período especificado.
    """
    end_date = datetime.utcnow()
    start_date = end_date - timedelta(days=days_back)

    service = CorrelationService(db)

    try:
        result = await service.calculate_multiple_correlations(
            start_date=start_date, end_date=end_date, max_lag_days=30
        )

        # Filtrar apenas correlações significativas
        significant_correlations = [
            c for c in result["correlations"]
            if c.get("is_significant") and c.get("correlation_coefficient") is not None
        ]

        return {
            "period_days": days_back,
            "period_start": start_date.isoformat(),
            "period_end": end_date.isoformat(),
            "total_analyzed": result["total_combinations"],
            "significant_count": len(significant_correlations),
            "significant_correlations": [
                {
                    "description": c["description"],
                    "climate_indicator": c["climate_indicator"],
                    "health_indicator": c["health_indicator"],
                    "correlation": c["correlation_coefficient"],
                    "p_value": c["p_value"],
                    "optimal_lag_days": c["optimal_lag_days"],
                    "interpretation": c["interpretation"],
                }
                for c in significant_correlations
            ],
            "summary": result["summary"],
        }

    except Exception as e:
        logger.error(f"Error generating correlation summary: {e}")
        raise HTTPException(status_code=500, detail=f"Error generating summary: {str(e)}")
