"""
Endpoints para classificações de risco.
"""
from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional, List
from datetime import datetime, timedelta
from app.db.postgres import get_db
from app.services.classification_service import ClassificationService
from app.schemas.classification import (
    ClassificationResponse,
    RiskAssessment,
    RiskStatistics,
    RiskLevel,
)
from app.core.logging import get_logger

router = APIRouter()
logger = get_logger(__name__)


@router.post("/classifications/classify-measurement/{measurement_id}", response_model=ClassificationResponse)
async def classify_measurement(
    measurement_id: int,
    force_reclassify: bool = Query(False, description="Forçar reclassificação mesmo se já existir"),
    db: AsyncSession = Depends(get_db),
):
    """
    Classifica uma medição individual baseada em regras determinísticas.

    - **measurement_id**: ID da medição a classificar
    - **force_reclassify**: Se True, reclassifica mesmo que já exista classificação
    """
    service = ClassificationService(db)

    result = await service.classify_measurement(measurement_id, force_reclassify)

    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Measurement {measurement_id} not found or not applicable for classification",
        )

    return result


@router.get("/classifications/measurement/{measurement_id}", response_model=List[ClassificationResponse])
async def get_classifications_for_measurement(
    measurement_id: int,
    db: AsyncSession = Depends(get_db),
):
    """
    Retorna todas as classificações de uma medição específica.

    - **measurement_id**: ID da medição
    """
    service = ClassificationService(db)
    classifications = await service.get_classifications_for_measurement(measurement_id)

    return classifications


@router.get("/classifications/{classification_id}", response_model=ClassificationResponse)
async def get_classification(
    classification_id: int,
    db: AsyncSession = Depends(get_db),
):
    """
    Retorna uma classificação por ID.

    - **classification_id**: ID da classificação
    """
    service = ClassificationService(db)
    classification = await service.get_classification(classification_id)

    if not classification:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Classification {classification_id} not found"
        )

    return classification


@router.post("/classifications/classify-recent")
async def classify_recent_measurements(
    hours: int = Query(24, ge=1, le=168, description="Horas para trás (1-168)"),
    indicator_codes: Optional[List[str]] = Query(None, description="Códigos dos indicadores específicos"),
    db: AsyncSession = Depends(get_db),
):
    """
    Classifica medições recentes que ainda não foram classificadas.

    - **hours**: Número de horas para trás a considerar (1 a 168)
    - **indicator_codes**: Lista de códigos de indicadores específicos (opcional)

    Útil para classificação em lote após ingestão de dados.
    """
    service = ClassificationService(db)

    result = await service.classify_recent_measurements(hours, indicator_codes)

    return {
        "message": "Classification batch completed",
        "details": result,
    }


@router.get("/risk/assessment", response_model=RiskAssessment)
async def get_current_risk_assessment(
    territory_code: Optional[str] = Query(None, description="Código do território"),
    indicator_codes: Optional[List[str]] = Query(None, description="Códigos dos indicadores"),
    db: AsyncSession = Depends(get_db),
):
    """
    Retorna avaliação de risco atual consolidada.

    - **territory_code**: Código do território (opcional)
    - **indicator_codes**: Lista de códigos de indicadores a considerar (opcional)

    Agrega classificações recentes e retorna avaliação geral com recomendações.
    """
    service = ClassificationService(db)

    assessment = await service.assess_current_risk(territory_code, indicator_codes)

    return assessment


@router.get("/risk/statistics", response_model=RiskStatistics)
async def get_risk_statistics(
    start_date: Optional[datetime] = Query(None, description="Data inicial"),
    end_date: Optional[datetime] = Query(None, description="Data final"),
    classification_type: Optional[str] = Query(None, description="Tipo de classificação"),
    territory_code: Optional[str] = Query(None, description="Código do território"),
    db: AsyncSession = Depends(get_db),
):
    """
    Retorna estatísticas agregadas de classificações em um período.

    - **start_date**: Data inicial (padrão: 7 dias atrás)
    - **end_date**: Data final (padrão: agora)
    - **classification_type**: Tipo de classificação (ex: 'rainfall_risk')
    - **territory_code**: Código do território

    Útil para análise de tendências e histórico de risco.
    """
    # Defaults: últimos 7 dias
    if not end_date:
        end_date = datetime.utcnow()
    if not start_date:
        start_date = end_date - timedelta(days=7)

    service = ClassificationService(db)

    stats = await service.get_risk_statistics(start_date, end_date, classification_type, territory_code)

    return stats


@router.get("/risk/levels", response_model=List[RiskLevel])
async def get_risk_levels():
    """
    Retorna a lista de níveis de risco disponíveis no sistema.

    Útil para frontend mostrar escala de cores/ícones.
    """
    return list(ClassificationService.RISK_LEVELS.values())
