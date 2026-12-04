"""
Serviço de Detecção de Anomalias em Indicadores Climáticos e Epidemiológicos.

Implementa métodos estatísticos para identificar valores anômalos:
- Z-Score (desvios padrão)
- IQR (Interquartile Range)
- Limite dinâmico baseado em histórico

Detecta:
- Picos de precipitação
- Temperaturas extremas
- Surtos epidemiológicos
- Valores fora do padrão histórico
"""
from datetime import datetime
from typing import List, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from app.domain.models import Measurement, Indicator
from app.core.logging import get_logger
import numpy as np

logger = get_logger(__name__)


class AnomalyService:
    """Serviço para detecção de anomalias estatísticas."""

    def __init__(self, db_session: AsyncSession):
        self.db = db_session

    async def detect_anomalies(
        self,
        indicator_code: str,
        start_date: datetime,
        end_date: datetime,
        method: str = "zscore",
        threshold: float = 3.0,
        min_samples: int = 30,
    ) -> Dict[str, Any]:
        """
        Detecta anomalias em um indicador usando método estatístico.

        Args:
            indicator_code: Código do indicador (ex: 'precipitation', 'dengue_casos_est')
            start_date: Data inicial do período de análise
            end_date: Data final do período de análise
            method: Método de detecção ('zscore', 'iqr', 'historical')
            threshold: Limite para classificar como anomalia
                      - zscore: número de desvios padrão (padrão: 3.0)
                      - iqr: multiplicador do IQR (padrão: 1.5)
            min_samples: Número mínimo de amostras para cálculo confiável

        Returns:
            Dict contendo:
            - anomalies: Lista de anomalias detectadas
            - statistics: Estatísticas da série temporal
            - method: Método utilizado
            - metadata: Informações sobre a análise
        """
        # Buscar indicador
        result = await self.db.execute(select(Indicator).filter(Indicator.code == indicator_code))
        indicator = result.scalar_one_or_none()

        if not indicator:
            logger.warning(f"Indicator not found: {indicator_code}")
            return {
                "indicator_code": indicator_code,
                "error": "Indicador não encontrado",
                "anomalies": [],
            }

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

        if len(measurements) < min_samples:
            logger.warning(
                f"Insufficient data for anomaly detection: {len(measurements)} < {min_samples}"
            )
            return {
                "indicator_code": indicator_code,
                "indicator_name": indicator.name,
                "period_start": start_date.isoformat(),
                "period_end": end_date.isoformat(),
                "total_measurements": len(measurements),
                "anomalies": [],
                "message": f"Dados insuficientes para análise confiável (mínimo: {min_samples})",
            }

        # Extrair valores
        values = np.array([m.value for m in measurements])

        # Calcular estatísticas
        statistics = {
            "mean": float(np.mean(values)),
            "median": float(np.median(values)),
            "std": float(np.std(values)),
            "min": float(np.min(values)),
            "max": float(np.max(values)),
            "q1": float(np.percentile(values, 25)),
            "q3": float(np.percentile(values, 75)),
            "count": len(values),
        }

        # Detectar anomalias baseado no método
        if method == "zscore":
            anomaly_indices = self._detect_zscore(values, threshold)
        elif method == "iqr":
            anomaly_indices = self._detect_iqr(values, threshold)
        elif method == "historical":
            anomaly_indices = self._detect_historical(values, threshold)
        else:
            raise ValueError(f"Método inválido: {method}. Use 'zscore', 'iqr' ou 'historical'")

        # Montar lista de anomalias
        anomalies = []
        for idx in anomaly_indices:
            measurement = measurements[idx]
            value = values[idx]

            # Calcular magnitude da anomalia
            if method == "zscore":
                z_score = (value - statistics["mean"]) / statistics["std"]
                magnitude = abs(z_score)
                severity = self._classify_severity_zscore(magnitude)
            elif method == "iqr":
                iqr = statistics["q3"] - statistics["q1"]
                lower_bound = statistics["q1"] - threshold * iqr
                upper_bound = statistics["q3"] + threshold * iqr
                magnitude = max(
                    abs(value - upper_bound) if value > upper_bound else 0,
                    abs(value - lower_bound) if value < lower_bound else 0,
                )
                severity = self._classify_severity_iqr(value, lower_bound, upper_bound, iqr)
            else:  # historical
                magnitude = abs(value - statistics["median"]) / statistics["std"] if statistics["std"] > 0 else 0
                severity = self._classify_severity_zscore(magnitude)

            anomalies.append({
                "id": measurement.id,
                "timestamp": measurement.reference_time.isoformat(),
                "value": float(value),
                "unit": measurement.unit,
                "measurement_type": measurement.measurement_type,
                "magnitude": float(magnitude),
                "severity": severity,
                "reference_mean": statistics["mean"],
                "reference_std": statistics["std"],
                "z_score": float((value - statistics["mean"]) / statistics["std"]) if method == "zscore" else None,
                "metadata": measurement.metadata,
            })

        logger.info(
            f"Anomaly detection for {indicator_code}: {len(anomalies)} anomalies found "
            f"using {method} method (threshold={threshold})"
        )

        return {
            "indicator_code": indicator_code,
            "indicator_name": indicator.name,
            "indicator_unit": indicator.unit,
            "period_start": start_date.isoformat(),
            "period_end": end_date.isoformat(),
            "method": method,
            "threshold": threshold,
            "total_measurements": len(measurements),
            "anomalies_count": len(anomalies),
            "anomalies": anomalies,
            "statistics": statistics,
            "interpretation": self._interpret_anomalies(len(anomalies), len(measurements), indicator.name, method),
        }

    def _detect_zscore(self, values: np.ndarray, threshold: float) -> List[int]:
        """Detecta anomalias usando Z-Score (desvios padrão)."""
        mean = np.mean(values)
        std = np.std(values)

        if std == 0:
            return []

        z_scores = np.abs((values - mean) / std)
        return np.where(z_scores > threshold)[0].tolist()

    def _detect_iqr(self, values: np.ndarray, threshold: float = 1.5) -> List[int]:
        """Detecta anomalias usando Interquartile Range (IQR)."""
        q1 = np.percentile(values, 25)
        q3 = np.percentile(values, 75)
        iqr = q3 - q1

        lower_bound = q1 - threshold * iqr
        upper_bound = q3 + threshold * iqr

        return np.where((values < lower_bound) | (values > upper_bound))[0].tolist()

    def _detect_historical(self, values: np.ndarray, threshold: float) -> List[int]:
        """
        Detecta anomalias baseado em limite histórico dinâmico.
        Usa janela deslizante para calcular média e desvio local.
        """
        window_size = min(30, len(values) // 3)
        if window_size < 5:
            # Se janela muito pequena, usa zscore global
            return self._detect_zscore(values, threshold)

        anomalies = []
        for i in range(len(values)):
            # Define janela (excluindo ponto atual)
            start = max(0, i - window_size)
            end = min(len(values), i + window_size + 1)

            window = np.concatenate([values[start:i], values[i+1:end]])

            if len(window) < 5:
                continue

            local_mean = np.mean(window)
            local_std = np.std(window)

            if local_std == 0:
                continue

            z_score = abs((values[i] - local_mean) / local_std)

            if z_score > threshold:
                anomalies.append(i)

        return anomalies

    def _classify_severity_zscore(self, z_score: float) -> str:
        """Classifica severidade baseado no z-score."""
        if z_score >= 5.0:
            return "crítica"
        elif z_score >= 4.0:
            return "alta"
        elif z_score >= 3.0:
            return "moderada"
        else:
            return "baixa"

    def _classify_severity_iqr(self, value: float, lower: float, upper: float, iqr: float) -> str:
        """Classifica severidade baseado no IQR."""
        if value > upper:
            distance = value - upper
        else:
            distance = lower - value

        if distance > 3 * iqr:
            return "crítica"
        elif distance > 2 * iqr:
            return "alta"
        elif distance > 1.5 * iqr:
            return "moderada"
        else:
            return "baixa"

    def _interpret_anomalies(
        self, anomalies_count: int, total_measurements: int, indicator_name: str, method: str
    ) -> str:
        """Interpreta resultados da detecção de anomalias."""
        percentage = (anomalies_count / total_measurements * 100) if total_measurements > 0 else 0

        interpretation = (
            f"Foram detectadas {anomalies_count} anomalias em {total_measurements} medições "
            f"de {indicator_name} ({percentage:.1f}% do total) usando o método {method}. "
        )

        if percentage == 0:
            interpretation += "Não foram identificados valores anômalos no período analisado."
        elif percentage < 1:
            interpretation += "A baixa frequência de anomalias sugere comportamento estável do indicador."
        elif percentage < 5:
            interpretation += "Anomalias ocasionais detectadas, dentro do esperado para variabilidade natural."
        elif percentage < 10:
            interpretation += "⚠️ Frequência moderada de anomalias - recomenda-se investigação."
        else:
            interpretation += "⚠️ Alta frequência de anomalias - pode indicar problema na coleta ou evento extremo."

        return interpretation

    async def detect_multiple_indicators(
        self,
        indicator_codes: List[str],
        start_date: datetime,
        end_date: datetime,
        method: str = "zscore",
        threshold: float = 3.0,
    ) -> Dict[str, Any]:
        """
        Detecta anomalias em múltiplos indicadores simultaneamente.

        Args:
            indicator_codes: Lista de códigos de indicadores
            start_date: Data inicial
            end_date: Data final
            method: Método de detecção
            threshold: Limite para classificar como anomalia

        Returns:
            Dict com resultados agregados
        """
        results = []

        for code in indicator_codes:
            try:
                result = await self.detect_anomalies(
                    indicator_code=code,
                    start_date=start_date,
                    end_date=end_date,
                    method=method,
                    threshold=threshold,
                )
                results.append(result)
            except Exception as e:
                logger.error(f"Error detecting anomalies for {code}: {e}")
                results.append({
                    "indicator_code": code,
                    "error": str(e),
                    "anomalies": [],
                })

        total_anomalies = sum(r.get("anomalies_count", 0) for r in results)

        return {
            "period_start": start_date.isoformat(),
            "period_end": end_date.isoformat(),
            "method": method,
            "threshold": threshold,
            "total_indicators": len(indicator_codes),
            "total_anomalies": total_anomalies,
            "results": results,
            "summary": self._summarize_multiple_anomalies(results),
        }

    def _summarize_multiple_anomalies(self, results: List[Dict[str, Any]]) -> str:
        """Gera resumo executivo de anomalias em múltiplos indicadores."""
        anomaly_results = [r for r in results if r.get("anomalies_count", 0) > 0]

        if not anomaly_results:
            return "Nenhuma anomalia detectada em nenhum dos indicadores analisados."

        summary_parts = ["Anomalias detectadas:"]

        for result in anomaly_results:
            name = result.get("indicator_name", result.get("indicator_code"))
            count = result.get("anomalies_count", 0)
            total = result.get("total_measurements", 0)
            percentage = (count / total * 100) if total > 0 else 0

            summary_parts.append(f"  • {name}: {count} anomalias ({percentage:.1f}%)")

        return "\n".join(summary_parts)
