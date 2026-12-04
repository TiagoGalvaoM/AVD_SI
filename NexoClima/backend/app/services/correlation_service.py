"""
Serviço de Análise de Correlação entre Indicadores Climáticos e Epidemiológicos.

Implementa análises estatísticas para identificar correlações entre:
- Precipitação × Casos de Dengue/Chikungunya/Zika
- Temperatura × Casos de Arboviroses
- Umidade × Casos de Arboviroses

Utiliza análise de correlação cruzada (cross-correlation) com lag temporal
para identificar defasagens entre eventos climáticos e picos epidemiológicos.
"""
from datetime import datetime
from typing import List, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from app.domain.models import Measurement, Indicator
from app.core.logging import get_logger
import numpy as np
from scipy import stats
from scipy.signal import correlate

logger = get_logger(__name__)


class CorrelationService:
    """Serviço para análise de correlação entre indicadores."""

    def __init__(self, db_session: AsyncSession):
        self.db = db_session

    async def calculate_cross_correlation(
        self,
        climate_indicator: str,
        health_indicator: str,
        start_date: datetime,
        end_date: datetime,
        max_lag_days: int = 30,
    ) -> Dict[str, Any]:
        """
        Calcula correlação cruzada entre indicador climático e epidemiológico.

        Args:
            climate_indicator: Código do indicador climático (ex: 'precipitation', 'temp_2m')
            health_indicator: Código do indicador de saúde (ex: 'dengue_casos_est')
            start_date: Data inicial do período
            end_date: Data final do período
            max_lag_days: Máximo de dias de defasagem a considerar

        Returns:
            Dict contendo:
            - correlation_coefficient: Coeficiente de correlação de Pearson
            - p_value: Valor-p da correlação
            - optimal_lag_days: Lag (defasagem) com maior correlação
            - lag_correlation: Correlação no lag ótimo
            - time_series: Dados das séries temporais
            - cross_correlation: Array de correlação cruzada por lag
        """
        # Buscar dados climáticos
        climate_data = await self._get_time_series(climate_indicator, start_date, end_date)

        # Buscar dados epidemiológicos
        health_data = await self._get_time_series(health_indicator, start_date, end_date)

        if not climate_data or not health_data:
            logger.warning(
                f"Insufficient data for correlation: climate={len(climate_data)}, health={len(health_data)}"
            )
            return {
                "correlation_coefficient": None,
                "p_value": None,
                "optimal_lag_days": None,
                "lag_correlation": None,
                "message": "Dados insuficientes para análise de correlação",
            }

        # Agrupar por dia (média diária)
        climate_daily = self._aggregate_daily(climate_data)
        health_daily = self._aggregate_daily(health_data)

        # Alinhar séries temporais
        aligned_data = self._align_time_series(climate_daily, health_daily)

        if len(aligned_data["dates"]) < 7:
            logger.warning(f"Not enough aligned data points: {len(aligned_data['dates'])}")
            return {
                "correlation_coefficient": None,
                "p_value": None,
                "optimal_lag_days": None,
                "lag_correlation": None,
                "message": "Dados alinhados insuficientes (< 7 dias)",
            }

        climate_values = np.array(aligned_data["climate"])
        health_values = np.array(aligned_data["health"])

        # Calcular correlação de Pearson (lag zero)
        correlation, p_value = stats.pearsonr(climate_values, health_values)

        # Calcular correlação cruzada com lags
        cross_corr = correlate(climate_values - np.mean(climate_values), health_values - np.mean(health_values), mode="full")
        cross_corr = cross_corr / (np.std(climate_values) * np.std(health_values) * len(climate_values))

        # Encontrar lag ótimo (dentro do max_lag_days)
        center_idx = len(cross_corr) // 2
        lag_range = min(max_lag_days, len(cross_corr) // 2)

        # Lags positivos: clima precede saúde (esperado)
        positive_lags = cross_corr[center_idx : center_idx + lag_range]
        optimal_lag_idx = np.argmax(np.abs(positive_lags))
        optimal_lag_days = optimal_lag_idx
        lag_correlation = positive_lags[optimal_lag_idx]

        logger.info(
            f"Correlation analysis: {climate_indicator} × {health_indicator} | "
            f"r={correlation:.3f}, p={p_value:.4f}, optimal_lag={optimal_lag_days}d, lag_r={lag_correlation:.3f}"
        )

        return {
            "climate_indicator": climate_indicator,
            "health_indicator": health_indicator,
            "period_start": start_date.isoformat(),
            "period_end": end_date.isoformat(),
            "data_points": len(aligned_data["dates"]),
            "correlation_coefficient": float(correlation),
            "p_value": float(p_value),
            "is_significant": p_value < 0.05,
            "optimal_lag_days": int(optimal_lag_days),
            "lag_correlation": float(lag_correlation),
            "interpretation": self._interpret_correlation(correlation, p_value, optimal_lag_days, lag_correlation),
            "time_series": {
                "dates": [d.isoformat() for d in aligned_data["dates"]],
                "climate_values": climate_values.tolist(),
                "health_values": health_values.tolist(),
            },
            "cross_correlation_lags": list(range(0, lag_range)),
            "cross_correlation_values": positive_lags.tolist(),
        }

    async def _get_time_series(
        self, indicator_code: str, start_date: datetime, end_date: datetime
    ) -> List[Dict[str, Any]]:
        """Busca série temporal de um indicador."""
        # Buscar indicador
        result = await self.db.execute(select(Indicator).filter(Indicator.code == indicator_code))
        indicator = result.scalar_one_or_none()

        if not indicator:
            logger.warning(f"Indicator not found: {indicator_code}")
            return []

        # Buscar medições
        result = await self.db.execute(
            select(Measurement)
            .filter(
                and_(
                    Measurement.indicator_id == indicator.id,
                    Measurement.reference_time >= start_date,
                    Measurement.reference_time <= end_date,
                )
            )
            .order_by(Measurement.reference_time)
        )

        measurements = result.scalars().all()

        return [{"date": m.reference_time, "value": m.value} for m in measurements]

    def _aggregate_daily(self, time_series: List[Dict[str, Any]]) -> Dict[datetime, float]:
        """Agrega valores para média diária."""
        daily_data: Dict[datetime, List[float]] = {}

        for entry in time_series:
            date = entry["date"].date()
            date_key = datetime.combine(date, datetime.min.time())

            if date_key not in daily_data:
                daily_data[date_key] = []

            daily_data[date_key].append(entry["value"])

        # Calcular média diária
        return {date: np.mean(values) for date, values in daily_data.items()}

    def _align_time_series(
        self, series1: Dict[datetime, float], series2: Dict[datetime, float]
    ) -> Dict[str, List]:
        """Alinha duas séries temporais nas datas comuns."""
        common_dates = sorted(set(series1.keys()) & set(series2.keys()))

        return {
            "dates": common_dates,
            "climate": [series1[d] for d in common_dates],
            "health": [series2[d] for d in common_dates],
        }

    def _interpret_correlation(
        self, correlation: float, p_value: float, optimal_lag: int, lag_corr: float
    ) -> str:
        """Interpreta resultados da correlação em linguagem natural."""
        # Força da correlação
        abs_corr = abs(correlation)
        if abs_corr < 0.3:
            strength = "fraca"
        elif abs_corr < 0.7:
            strength = "moderada"
        else:
            strength = "forte"

        # Direção
        direction = "positiva" if correlation > 0 else "negativa"

        # Significância
        significance = "estatisticamente significativa" if p_value < 0.05 else "não significativa estatisticamente"

        # Lag
        lag_info = f"A correlação máxima ocorre com {optimal_lag} dias de defasagem (r={lag_corr:.3f})."

        interpretation = (
            f"Correlação {strength} e {direction} (r={correlation:.3f}, p={p_value:.4f}), "
            f"{significance}. {lag_info} "
        )

        if p_value >= 0.05:
            interpretation += "⚠️ Resultado não conclusivo - pode ser devido a amostra insuficiente ou ausência de relação real."

        return interpretation

    async def calculate_multiple_correlations(
        self, start_date: datetime, end_date: datetime, max_lag_days: int = 30
    ) -> Dict[str, Any]:
        """
        Calcula correlações para múltiplas combinações de indicadores.

        Args:
            start_date: Data inicial
            end_date: Data final
            max_lag_days: Máximo de dias de lag

        Returns:
            Dict com correlações para diferentes combinações
        """
        # Combinações de interesse
        combinations = [
            ("precipitation", "dengue_casos_est", "Precipitação × Dengue"),
            ("precipitation", "chik_casos_est", "Precipitação × Chikungunya"),
            ("precipitation", "zika_casos_est", "Precipitação × Zika"),
            ("temp_2m", "dengue_casos_est", "Temperatura × Dengue"),
            ("humidity", "dengue_casos_est", "Umidade × Dengue"),
        ]

        results = []

        for climate_ind, health_ind, description in combinations:
            try:
                correlation_result = await self.calculate_cross_correlation(
                    climate_indicator=climate_ind,
                    health_indicator=health_ind,
                    start_date=start_date,
                    end_date=end_date,
                    max_lag_days=max_lag_days,
                )

                correlation_result["description"] = description
                results.append(correlation_result)

            except Exception as e:
                logger.error(f"Error calculating correlation {description}: {e}")
                results.append({
                    "description": description,
                    "climate_indicator": climate_ind,
                    "health_indicator": health_ind,
                    "error": str(e),
                })

        return {
            "period_start": start_date.isoformat(),
            "period_end": end_date.isoformat(),
            "max_lag_days": max_lag_days,
            "total_combinations": len(combinations),
            "successful_analyses": sum(1 for r in results if "correlation_coefficient" in r and r["correlation_coefficient"] is not None),
            "correlations": results,
            "summary": self._summarize_correlations(results),
        }

    def _summarize_correlations(self, correlations: List[Dict[str, Any]]) -> str:
        """Gera resumo executivo das correlações."""
        significant = [
            c for c in correlations
            if c.get("is_significant") and c.get("correlation_coefficient") is not None
        ]

        if not significant:
            return "Nenhuma correlação estatisticamente significativa encontrada no período analisado."

        summary_parts = ["Correlações significativas encontradas:"]

        for corr in significant:
            desc = corr.get("description", "")
            r = corr.get("correlation_coefficient", 0)
            lag = corr.get("optimal_lag_days", 0)
            summary_parts.append(f"  • {desc}: r={r:.3f}, lag={lag} dias")

        return "\n".join(summary_parts)
