"""
Endpoints de API para Detecção de Anomalias.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional
from datetime import datetime, timedelta
from app.db.postgres import get_db
from app.services.anomaly_service import AnomalyService
from app.core.logging import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/anomalies", tags=["anomalies"])


@router.get("/detect")
async def detect_anomalies(
    indicator: str = Query(..., description="Código do indicador (ex: precipitation, dengue_casos_est)"),
    start_date: Optional[str] = Query(None, description="Data inicial (ISO 8601)"),
    end_date: Optional[str] = Query(None, description="Data final (ISO 8601)"),
    method: str = Query("zscore", description="Método de detecção (zscore, iqr, historical)"),
    threshold: float = Query(3.0, description="Limite para classificar como anomalia"),
    min_samples: int = Query(30, description="Número mínimo de amostras para análise confiável"),
    db: AsyncSession = Depends(get_db),
):
    """
    Detecta anomalias em um indicador usando método estatístico.

    Métodos disponíveis:
    - **zscore**: Desvios padrão (threshold = número de σ, padrão: 3.0)
    - **iqr**: Interquartile Range (threshold = multiplicador do IQR, padrão: 1.5)
    - **historical**: Limite dinâmico com janela deslizante

    Retorna:
    - Lista de anomalias detectadas com severidade (baixa, moderada, alta, crítica)
    - Estatísticas da série temporal (média, mediana, desvio padrão, quartis)
    - Interpretação dos resultados em linguagem natural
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

    # Validar método
    if method not in ["zscore", "iqr", "historical"]:
        raise HTTPException(
            status_code=400,
            detail="Método inválido. Use 'zscore', 'iqr' ou 'historical'."
        )

    service = AnomalyService(db)

    try:
        result = await service.detect_anomalies(
            indicator_code=indicator,
            start_date=start,
            end_date=end,
            method=method,
            threshold=threshold,
            min_samples=min_samples,
        )

        return result

    except Exception as e:
        logger.error(f"Error detecting anomalies for {indicator}: {e}")
        raise HTTPException(status_code=500, detail=f"Error detecting anomalies: {str(e)}")


@router.get("/multiple")
async def detect_multiple_anomalies(
    start_date: Optional[str] = Query(None, description="Data inicial (ISO 8601)"),
    end_date: Optional[str] = Query(None, description="Data final (ISO 8601)"),
    method: str = Query("zscore", description="Método de detecção"),
    threshold: float = Query(3.0, description="Limite para classificar como anomalia"),
    db: AsyncSession = Depends(get_db),
):
    """
    Detecta anomalias em múltiplos indicadores simultaneamente.

    Analisa:
    - **Clima**: Precipitação, Temperatura, Umidade
    - **Epidemiologia**: Dengue, Chikungunya, Zika (casos estimados)

    Útil para identificar eventos extremos simultâneos ou surtos epidemiológicos.

    Retorna análise consolidada de todos os indicadores.
    """
    # Parse dates
    if start_date:
        start = datetime.fromisoformat(start_date.replace("Z", "+00:00"))
    else:
        start = datetime.utcnow() - timedelta(days=90)

    if end_date:
        end = datetime.fromisoformat(end_date.replace("Z", "+00:00"))
    else:
        end = datetime.utcnow()

    # Validar método
    if method not in ["zscore", "iqr", "historical"]:
        raise HTTPException(
            status_code=400,
            detail="Método inválido. Use 'zscore', 'iqr' ou 'historical'."
        )

    # Indicadores de interesse
    indicators = [
        "precipitation",
        "temp_2m",
        "humidity",
        "dengue_casos_est",
        "chik_casos_est",
        "zika_casos_est",
    ]

    service = AnomalyService(db)

    try:
        result = await service.detect_multiple_indicators(
            indicator_codes=indicators,
            start_date=start,
            end_date=end,
            method=method,
            threshold=threshold,
        )

        return result

    except Exception as e:
        logger.error(f"Error detecting multiple anomalies: {e}")
        raise HTTPException(status_code=500, detail=f"Error detecting anomalies: {str(e)}")


@router.get("/summary")
async def get_anomaly_summary(
    days_back: int = Query(30, description="Número de dias para trás a considerar"),
    method: str = Query("climatological", description="climatological (padrão: compara com a mesma época dos anos anteriores), zscore, iqr ou historical"),
    db: AsyncSession = Depends(get_db),
):
    """
    Retorna resumo executivo de anomalias recentes.

    Útil para dashboard - mostra eventos anômalos mais recentes
    em todos os indicadores monitorados.

    Retorna apenas anomalias de severidade **moderada** ou superior.
    """
    if method == "climatological":
        from app.analytics import climate_anomalies

        return await climate_anomalies.detect(db, days_back=days_back)

    end_date = datetime.utcnow()
    start_date = end_date - timedelta(days=days_back)

    # Validar método
    if method not in ["zscore", "iqr", "historical"]:
        raise HTTPException(
            status_code=400,
            detail="Método inválido. Use 'zscore', 'iqr' ou 'historical'."
        )

    indicators = [
        "precipitation",
        "temp_2m",
        "humidity",
        "dengue_casos_est",
        "chik_casos_est",
        "zika_casos_est",
    ]

    service = AnomalyService(db)

    try:
        result = await service.detect_multiple_indicators(
            indicator_codes=indicators,
            start_date=start_date,
            end_date=end_date,
            method=method,
            threshold=3.0,
        )

        # Filtrar apenas anomalias de severidade moderada ou superior
        significant_anomalies = []

        for indicator_result in result["results"]:
            if "anomalies" in indicator_result and indicator_result["anomalies"]:
                for anomaly in indicator_result["anomalies"]:
                    if anomaly["severity"] in ["moderada", "alta", "crítica"]:
                        significant_anomalies.append({
                            "indicator_code": indicator_result["indicator_code"],
                            "indicator_name": indicator_result.get("indicator_name", indicator_result["indicator_code"]),
                            "indicator_unit": indicator_result.get("indicator_unit", ""),
                            "timestamp": anomaly["timestamp"],
                            "value": anomaly["value"],
                            "unit": anomaly["unit"],
                            "magnitude": anomaly["magnitude"],
                            "severity": anomaly["severity"],
                            "z_score": anomaly.get("z_score"),
                            "reference_mean": anomaly["reference_mean"],
                            "reference_std": anomaly["reference_std"],
                        })

        # Ordenar por timestamp (mais recente primeiro)
        significant_anomalies.sort(key=lambda x: x["timestamp"], reverse=True)

        return {
            "period_days": days_back,
            "period_start": start_date.isoformat(),
            "period_end": end_date.isoformat(),
            "method": method,
            "total_analyzed_indicators": result["total_indicators"],
            "total_anomalies_found": result["total_anomalies"],
            "significant_anomalies_count": len(significant_anomalies),
            "significant_anomalies": significant_anomalies[:20],  # Limitar a 20 mais recentes
            "summary": result["summary"],
            "severity_distribution": {
                "crítica": len([a for a in significant_anomalies if a["severity"] == "crítica"]),
                "alta": len([a for a in significant_anomalies if a["severity"] == "alta"]),
                "moderada": len([a for a in significant_anomalies if a["severity"] == "moderada"]),
            },
        }

    except Exception as e:
        logger.error(f"Error generating anomaly summary: {e}")
        raise HTTPException(status_code=500, detail=f"Error generating summary: {str(e)}")
