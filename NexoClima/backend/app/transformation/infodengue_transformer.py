"""
Transformador de dados epidemiológicos (InfoDengue).
"""
from datetime import datetime, timezone
from typing import List
from app.core.logging import get_logger

logger = get_logger(__name__)

DISEASE_PREFIX = {"dengue": "dengue", "chikungunya": "chik", "zika": "zika"}

# campo InfoDengue -> (sufixo do indicador, unidade)
DISEASE_FIELDS = {
    "casos_est": ("casos_est", "cases"),
    "casos_est_min": ("casos_est_min", "cases"),
    "casos_est_max": ("casos_est_max", "cases"),
    "casos": ("casos", "cases"),
    "nivel": ("nivel_alerta", "level"),
    "Rt": ("rt", "ratio"),
    "p_inc100k": ("incidencia_100k", "per_100k"),
}

# Variáveis climáticas que o InfoDengue já agrega por SE (iguais entre doenças)
CLIMATE_FIELDS = {
    "tempmed": ("temp_media_epi", "celsius"),
    "umidmed": ("umidade_media_epi", "percent"),
}

NIVEL_COLOR = {1: "verde", 2: "amarelo", 3: "laranja", 4: "vermelho"}

# Catálogo de indicadores criados por esta fonte (usado no seed)
INDICATOR_CATALOG = [
    *[
        (
            f"{prefix}_{suffix}",
            f"{disease.capitalize()} - {suffix.replace('_', ' ')}",
            "epidemiology",
            unit,
        )
        for disease, prefix in DISEASE_PREFIX.items()
        for suffix, unit in DISEASE_FIELDS.values()
    ],
    ("temp_media_epi", "Temperatura média semanal (InfoDengue)", "climatology", "celsius"),
    ("umidade_media_epi", "Umidade média semanal (InfoDengue)", "climatology", "percent"),
]


def _to_float(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f else None  # descarta NaN


class InfoDengueTransformer:
    """Transforma dados brutos da API InfoDengue em measurements."""

    def transform(
        self,
        raw_payload: dict,
        source_id: int,
        indicator_ids: dict,
        territory_id: int,
        raw_ingestion_id: str,
    ) -> List[dict]:
        measurements: list[dict] = []
        collected_at = datetime.now(timezone.utc)
        climate_seen: set[tuple[str, datetime]] = set()

        for disease, records in raw_payload.get("data", {}).items():
            if not isinstance(records, list):
                logger.warning(f"Skipping {disease}: {records}")
                continue
            prefix = DISEASE_PREFIX.get(disease)
            if not prefix:
                continue

            for record in records:
                se, ini = record.get("SE"), record.get("data_iniSE")
                if se is None or not isinstance(ini, (int, float)):
                    continue
                reference_time = datetime.fromtimestamp(ini / 1000, tz=timezone.utc)
                se = str(se)
                meta = {
                    "disease": disease,
                    "epiweek": se,
                    "epiweek_year": int(se[:4]),
                    "epiweek_number": int(se[4:]),
                }

                def add(code: str, value: float, unit: str, extra: dict | None = None):
                    if code not in indicator_ids:
                        return
                    measurements.append(
                        {
                            "source_id": source_id,
                            "indicator_id": indicator_ids[code],
                            "territory_id": territory_id,
                            "reference_time": reference_time,
                            "collected_at": collected_at,
                            "value": value,
                            "unit": unit,
                            "measurement_type": "observed",
                            "raw_ingestion_id": raw_ingestion_id,
                            "metadata": {**meta, **(extra or {})},
                        }
                    )

                for field, (suffix, unit) in DISEASE_FIELDS.items():
                    value = _to_float(record.get(field))
                    if value is None:
                        continue
                    extra = (
                        {"nivel_color": NIVEL_COLOR.get(int(value), "desconhecido")}
                        if field == "nivel"
                        else None
                    )
                    add(f"{prefix}_{suffix}", value, unit, extra)

                for field, (code, unit) in CLIMATE_FIELDS.items():
                    value = _to_float(record.get(field))
                    if value is None or (code, reference_time) in climate_seen:
                        continue
                    climate_seen.add((code, reference_time))
                    add(code, value, unit)

        logger.info(f"Transformed {len(measurements)} epidemiological measurements")
        return measurements

    @staticmethod
    def validate_payload(payload: dict) -> bool:
        data = payload.get("data", {})
        return isinstance(data, dict) and any(
            isinstance(r, list) and r for r in data.values()
        )
