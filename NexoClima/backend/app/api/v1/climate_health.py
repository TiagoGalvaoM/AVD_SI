"""
Endpoints da análise Clima × Doenças.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics import climate_correlation, climate_health, district_analysis, forecast_log
from app.db.postgres import get_db

router = APIRouter()
REFRESH = Query(False, description="Ignora o cache (30 min) e recalcula")


@router.get("/climate-health/{disease}")
async def get_climate_health(disease: str, refresh: bool = REFRESH, db: AsyncSession = Depends(get_db)):
    """
    Relação clima → casos para dengue, chikungunya, zika ou leptospirose em Recife:
    série semanal integrada, perfil de defasagem, validação dos modelos (base, +chuva,
    +temperatura, +ambos), projeção com cenários de chuva e risco frente ao canal endêmico.
    """
    try:
        return await climate_health.analyze(db, disease, refresh=refresh)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/climate-correlations")
async def get_correlation_overview(refresh: bool = REFRESH, db: AsyncSession = Depends(get_db)):
    """Melhor correlação (sem sazonalidade) por doença × variável climática, mais a escala anual."""
    return await climate_correlation.overview(db, refresh=refresh)


@router.get("/climate-correlations/{disease}")
async def get_correlations(disease: str, refresh: bool = REFRESH, db: AsyncSession = Depends(get_db)):
    """
    Correlação de Spearman entre chuva, temperatura e umidade e os casos, com
    defasagens de 0 a 12 semanas; bruta e sem sazonalidade, p-valor corrigido para
    autocorrelação (N efetivo) e q-valor de Benjamini–Hochberg; escala anual.
    """
    try:
        return await climate_correlation.correlations(db, disease, refresh=refresh)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/forecast-log/{disease}")
async def get_forecast_log(disease: str, db: AsyncSession = Depends(get_db)):
    """
    Previsões registradas no dia em que foram emitidas × casos observados depois:
    erro médio absoluto por horizonte, viés, cobertura da faixa de 80% e acerto do nível
    de risco, comparados ao erro esperado pelo backtest.
    """
    try:
        return await forecast_log.evaluation(db, disease)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/forecast-log/record")
async def record_forecasts(db: AsyncSession = Depends(get_db)):
    """Grava a projeção atual de cada doença (o agendador faz isso todo dia às 07h)."""
    return await forecast_log.record_all(db)


@router.get("/climate-districts/{disease}")
async def get_climate_districts(disease: str, refresh: bool = REFRESH, db: AsyncSession = Depends(get_db)):
    """
    Clima × dengue, chikungunya ou zika por distrito sanitário (DS I–VIII): notificações,
    pico sazonal, correlação sem sazonalidade com chuva e temperatura (e parcial), escala
    anual e chuva atual das estações APAC em cada distrito.
    """
    try:
        return await district_analysis.analyze(db, disease, refresh=refresh)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
