"""
Transformador da série diária histórica (Open-Meteo Archive / ERA5).
"""
from datetime import datetime, timezone
from typing import List
from app.core.logging import get_logger

logger = get_logger(__name__)

# variável Open-Meteo -> (indicador interno, unidade)
VARIABLE_MAPPING = {
    "precipitation_sum": ("rain_daily", "mm"),
    "temperature_2m_mean": ("temp_mean_daily", "celsius"),
    "temperature_2m_max": ("temp_max_daily", "celsius"),
    "relative_humidity_2m_mean": ("humidity_mean_daily", "percent"),
}

INDICATOR_CATALOG = [
    ("rain_daily", "Chuva acumulada diária (reanálise ERA5)", "meteorology", "mm"),
    ("temp_mean_daily", "Temperatura média diária (reanálise ERA5)", "meteorology", "celsius"),
    ("temp_max_daily", "Temperatura máxima diária (reanálise ERA5)", "meteorology", "celsius"),
    ("humidity_mean_daily", "Umidade relativa média diária (reanálise ERA5)", "meteorology", "percent"),
]


class ClimateArchiveTransformer:
    def transform(
        self,
        raw_payload: dict,
        source_id: int,
        indicator_ids: dict,
        territory_id: int,
        raw_ingestion_id: str,
    ) -> List[dict]:
        daily = raw_payload.get("data", {}).get("daily", {})
        days = daily.get("time", [])
        collected_at = datetime.now(timezone.utc)
        out: list[dict] = []

        for var, (code, unit) in VARIABLE_MAPPING.items():
            if code not in indicator_ids:
                continue
            for day, value in zip(days, daily.get(var, [])):
                if value is None:
                    continue
                out.append(
                    {
                        "source_id": source_id,
                        "indicator_id": indicator_ids[code],
                        "territory_id": territory_id,
                        # dia local (America/Recife) guardado como 00:00 UTC do mesmo dia
                        "reference_time": datetime.fromisoformat(day).replace(tzinfo=timezone.utc),
                        "collected_at": collected_at,
                        "value": float(value),
                        "unit": unit,
                        "measurement_type": "observed",
                        "raw_ingestion_id": raw_ingestion_id,
                        "metadata": {"model": "era5_reanalysis", "aggregation": "daily"},
                    }
                )
        logger.info(f"Transformed {len(out)} daily climate measurements")
        return out

    @staticmethod
    def validate_payload(payload: dict) -> bool:
        return bool(payload.get("data", {}).get("daily", {}).get("time"))
