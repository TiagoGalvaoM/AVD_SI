"""
Conector para APAC Geoportal ArcGIS REST API.
API de monitoramento de chuvas em Pernambuco (dados observados).
"""
import httpx
from datetime import datetime
from typing import Optional, List
from app.ingestion.base import BaseConnector
from app.core.logging import get_logger

logger = get_logger(__name__)


class APACConnector(BaseConnector):
    """Conector para Geoportal APAC - Monitoramento de Chuvas PE."""

    def __init__(self):
        super().__init__("apac")
        self.base_url = "https://geoportal.apac.pe.gov.br/server/rest/services/met_monitoramento_chuvas_pe/MapServer"

        # Mapeamento de layers: intervalo de acumulação -> layer_id
        self.rainfall_layers = {
            "1h": 0,
            "3h": 1,
            "6h": 2,
            "12h": 3,
            "24h": 4,
            "48h": 5,
            "72h": 6,
        }

    async def fetch(self, intervals: Optional[List[str]] = None) -> dict:
        """
        Busca dados de chuva observada da APAC.

        Args:
            intervals: Lista de intervalos para consultar (ex: ["1h", "24h"])
                      Se None, consulta todos os intervalos disponíveis.

        Returns:
            Dict com dados de todas as estações e intervalos
        """
        if intervals is None:
            intervals = list(self.rainfall_layers.keys())

        # Validar intervalos solicitados
        invalid_intervals = [i for i in intervals if i not in self.rainfall_layers]
        if invalid_intervals:
            raise ValueError(f"Invalid intervals: {invalid_intervals}. Valid: {list(self.rainfall_layers.keys())}")

        self.logger.info(
            "Fetching APAC rainfall data",
            extra={
                "intervals": intervals,
                "total_layers": len(intervals),
            },
        )

        results = {}
        endpoint_used = None
        collected_at = datetime.utcnow()

        async with httpx.AsyncClient(timeout=30.0) as client:
            for interval in intervals:
                layer_id = self.rainfall_layers[interval]

                try:
                    # Endpoint: /MapServer/{layer_id}/query
                    endpoint = f"{self.base_url}/{layer_id}/query"
                    endpoint_used = endpoint

                    # Parâmetros para query ArcGIS REST
                    params = {
                        "where": "1=1",  # Retornar todos os registros
                        "outFields": "*",  # Todos os campos
                        "returnGeometry": "true",  # Incluir geometria (lat/lon)
                        "f": "json",  # Formato JSON
                    }

                    response = await client.get(endpoint, params=params)
                    response.raise_for_status()

                    data = response.json()

                    # Verificar se há features (estações)
                    features = data.get("features", [])

                    results[interval] = {
                        "layer_id": layer_id,
                        "features": features,
                        "feature_count": len(features),
                    }

                    self.logger.info(
                        f"APAC data fetched for {interval}",
                        extra={
                            "interval": interval,
                            "stations": len(features),
                            "status_code": response.status_code,
                        },
                    )

                except httpx.HTTPError as e:
                    self.logger.error(
                        f"Failed to fetch {interval} data from APAC",
                        extra={"interval": interval, "error": str(e)},
                    )
                    results[interval] = {"error": str(e), "features": []}

        return {
            "endpoint": endpoint_used,
            "params": {
                "intervals": intervals,
                "base_url": self.base_url,
            },
            "data": results,
            "collected_at": collected_at.isoformat(),
            "http_status": 200,
        }

    def get_reference_period(self, payload: dict) -> tuple[datetime, datetime]:
        """
        Extrai período de referência dos dados.

        Para APAC, o reference_time é a última leitura de cada estação.
        Como cada estação pode ter horário diferente, retornamos o range
        entre a leitura mais antiga e a mais recente do payload.
        """
        data = payload.get("data", {})

        all_timestamps = []

        for interval_data in data.values():
            features = interval_data.get("features", [])

            for feature in features:
                attributes = feature.get("attributes", {})
                # Campo esperado: ultima_leitura_data_hora ou similar
                timestamp_str = attributes.get("ultima_leitura_data_hora")

                if timestamp_str:
                    try:
                        from zoneinfo import ZoneInfo

                        # Formato esperado: "DD/MM/YYYY HH:MM" ou ISO
                        # Tentar parsing comum primeiro
                        if "/" in timestamp_str:
                            # Formato brasileiro: DD/MM/YYYY HH:MM
                            # APAC timestamps are in America/Recife timezone (UTC-3)
                            dt_naive = datetime.strptime(timestamp_str, "%d/%m/%Y %H:%M")
                            dt_local = dt_naive.replace(tzinfo=ZoneInfo("America/Recife"))
                            timestamp = dt_local.astimezone(ZoneInfo("UTC"))
                        else:
                            # ISO em horário local; a APAC às vezes repete a hora
                            # ("2026-12-01 20:00:00 20:00:00"): usa só os 19 primeiros caracteres
                            dt_naive = datetime.fromisoformat(timestamp_str.strip()[:19])
                            if dt_naive.tzinfo is None:
                                dt_naive = dt_naive.replace(tzinfo=ZoneInfo("America/Recife"))
                            timestamp = dt_naive.astimezone(ZoneInfo("UTC"))

                        all_timestamps.append(timestamp)
                    except (ValueError, TypeError) as e:
                        self.logger.warning(f"Failed to parse timestamp: {timestamp_str} - {e}")
                        continue

        if not all_timestamps:
            # Fallback: usar horário da coleta
            collected_at_str = payload.get("collected_at")
            if collected_at_str:
                collected_at = datetime.fromisoformat(collected_at_str)
                return collected_at, collected_at
            else:
                # Último fallback
                now = datetime.utcnow()
                return now, now

        # Retornar range de timestamps encontrados
        return min(all_timestamps), max(all_timestamps)

    def get_transformer(self):
        """Retorna transformador específico para dados APAC."""
        from app.transformation.apac_transformer import APACTransformer

        return APACTransformer()
