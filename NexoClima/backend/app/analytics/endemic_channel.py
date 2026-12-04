"""
Análise de Canal Endêmico para vigilância epidemiológica.

O Canal Endêmico é uma ferramenta estatística que estabelece limites históricos
de casos esperados para cada semana epidemiológica, permitindo identificar
situações epidêmicas.

Método: Cálculo de percentis (P25, P50, P75, P90) baseado em dados históricos.
"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from typing import List, Dict, Any, Optional
from datetime import datetime
import statistics


class EndemicChannelAnalyzer:
    """Calcula e analisa Canal Endêmico para arboviroses."""

    @staticmethod
    async def calculate_endemic_channel(
        db: AsyncSession,
        disease: str = "dengue",
        metric: str = "casos_notificados",
        start_year: int = 2014,
        end_year: Optional[int] = None,
        current_year: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Calcula o Canal Endêmico para uma doença específica.

        Args:
            db: Sessão do banco de dados
            disease: Nome da doença (dengue, chikungunya, zika)
            metric: Métrica a ser analisada
            start_year: Ano inicial do histórico
            end_year: Ano final do histórico (None = ano anterior ao atual)
            current_year: Ano atual para comparação (None = ano corrente)

        Returns:
            Dicionário com percentis por semana epidemiológica e dados do ano atual
        """
        # Mapear doença para prefixo do indicador
        disease_prefix = "dengue" if disease == "dengue" else disease[:4]
        indicator_code = f"{disease_prefix}_{metric}"

        # Determinar anos
        if end_year is None:
            end_year = datetime.now().year - 1
        if current_year is None:
            current_year = datetime.now().year

        # Query para buscar dados históricos agrupados por semana epidemiológica
        historical_query = text("""
            SELECT
                CAST(SUBSTRING(m.metadata->>'epiweek', 5, 2) AS INTEGER) as week_number,
                CAST(SUBSTRING(m.metadata->>'epiweek', 1, 4) AS INTEGER) as year,
                SUM(m.value) as total_cases
            FROM measurements m
            JOIN indicators i ON m.indicator_id = i.id
            WHERE i.code = :indicator_code
              AND CAST(SUBSTRING(m.metadata->>'epiweek', 1, 4) AS INTEGER) BETWEEN :start_year AND :end_year
              AND m.metadata->>'epiweek' IS NOT NULL
            GROUP BY week_number, year
            ORDER BY week_number, year
        """)

        result = await db.execute(
            historical_query,
            {
                "indicator_code": indicator_code,
                "start_year": start_year,
                "end_year": end_year,
            },
        )

        # Organizar dados por semana epidemiológica
        weekly_data: Dict[int, List[float]] = {}
        for row in result:
            week = row.week_number
            cases = float(row.total_cases)

            if week not in weekly_data:
                weekly_data[week] = []
            weekly_data[week].append(cases)

        # Calcular percentis para cada semana
        endemic_bands = []
        min_years_required = 3  # Mínimo recomendado pela OMS

        for week in range(1, 54):  # Semanas 1-53
            if week not in weekly_data:
                continue

            values = sorted(weekly_data[week])
            n = len(values)

            # Calcular percentis
            p25 = _calculate_percentile(values, 25)
            p50 = _calculate_percentile(values, 50)
            p75 = _calculate_percentile(values, 75)
            p90 = _calculate_percentile(values, 90)

            endemic_bands.append(
                {
                    "week": week,
                    "epiweek_label": f"SE {week:02d}",
                    "p25": round(p25, 1),
                    "p50": round(p50, 1),
                    "p75": round(p75, 1),
                    "p90": round(p90, 1),
                    "min": round(min(values), 1),
                    "max": round(max(values), 1),
                    "mean": round(statistics.mean(values), 1),
                    "years_count": n,
                    "sufficient_data": n >= min_years_required,
                }
            )

        # Buscar dados do ano atual
        current_query = text("""
            SELECT
                CAST(SUBSTRING(m.metadata->>'epiweek', 5, 2) AS INTEGER) as week_number,
                m.metadata->>'epiweek' as epiweek,
                SUM(m.value) as total_cases
            FROM measurements m
            JOIN indicators i ON m.indicator_id = i.id
            WHERE i.code = :indicator_code
              AND CAST(SUBSTRING(m.metadata->>'epiweek', 1, 4) AS INTEGER) = :current_year
              AND m.metadata->>'epiweek' IS NOT NULL
            GROUP BY week_number, epiweek
            ORDER BY week_number
        """)

        result = await db.execute(
            current_query,
            {"indicator_code": indicator_code, "current_year": current_year},
        )

        current_year_data = []
        for row in result:
            current_year_data.append(
                {
                    "week": row.week_number,
                    "epiweek": row.epiweek,
                    "cases": round(float(row.total_cases), 1),
                }
            )

        # Classificar cada semana do ano atual
        for week_data in current_year_data:
            week = week_data["week"]
            cases = week_data["cases"]

            # Encontrar banda correspondente
            band = next((b for b in endemic_bands if b["week"] == week), None)

            if band:
                # Classificar conforme percentis (apenas se dados suficientes)
                if band["sufficient_data"]:
                    if cases < band["p25"]:
                        classification = "Baixo"
                        alert_level = "success"
                    elif cases < band["p75"]:
                        classification = "Esperado"
                        alert_level = "normal"
                    elif cases < band["p90"]:
                        classification = "Alerta"
                        alert_level = "warning"
                    else:
                        classification = "Epidemia"
                        alert_level = "epidemic"
                else:
                    classification = "Dados Insuficientes"
                    alert_level = "insufficient"

                week_data["classification"] = classification
                week_data["alert_level"] = alert_level
                week_data["p50"] = band["p50"]
                week_data["p75"] = band["p75"]
                week_data["p90"] = band["p90"]

        # Verificar se há dados históricos suficientes
        years_available = len(set(row.year for row in await db.execute(
            text("""
                SELECT DISTINCT CAST(SUBSTRING(m.metadata->>'epiweek', 1, 4) AS INTEGER) as year
                FROM measurements m
                JOIN indicators i ON m.indicator_id = i.id
                WHERE i.code = :indicator_code
                  AND CAST(SUBSTRING(m.metadata->>'epiweek', 1, 4) AS INTEGER) BETWEEN :start_year AND :end_year
            """),
            {"indicator_code": indicator_code, "start_year": start_year, "end_year": end_year}
        )))

        sufficient_historical_data = years_available >= min_years_required

        return {
            "disease": disease,
            "metric": metric,
            "historical_period": f"{start_year}-{end_year}",
            "current_year": current_year,
            "endemic_bands": endemic_bands,
            "current_year_data": current_year_data,
            "total_weeks": len(endemic_bands),
            "years_available": years_available,
            "min_years_required": min_years_required,
            "sufficient_historical_data": sufficient_historical_data,
            "generated_at": datetime.utcnow().isoformat(),
        }


def _calculate_percentile(values: List[float], percentile: int) -> float:
    """
    Calcula percentil usando interpolação linear.

    Args:
        values: Lista de valores ordenados
        percentile: Percentil desejado (0-100)

    Returns:
        Valor do percentil
    """
    n = len(values)
    if n == 0:
        return 0.0

    k = (n - 1) * percentile / 100
    f = int(k)
    c = k - f

    if f + 1 < n:
        return values[f] + c * (values[f + 1] - values[f])
    else:
        return values[f]
