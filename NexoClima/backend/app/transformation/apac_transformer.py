"""
Transformador de dados de chuva observada (APAC Geoportal).
"""
from datetime import datetime, timedelta, timezone
from typing import List
from app.core.logging import get_logger

logger = get_logger(__name__)


class APACTransformer:
    """Transforma dados brutos da API APAC em modelo interno."""

    # Mapeamento de intervalos de chuva para indicadores internos
    INDICATOR_MAPPING = {
        "1h": {"code": "rain_1h_obs", "unit": "mm", "field": "hora_1"},
        "3h": {"code": "rain_3h_obs", "unit": "mm", "field": "horas_3"},
        "6h": {"code": "rain_6h_obs", "unit": "mm", "field": "horas_6"},
        "12h": {"code": "rain_12h_obs", "unit": "mm", "field": "horas_12"},
        "24h": {"code": "rain_24h_obs", "unit": "mm", "field": "horas_24"},
        "48h": {"code": "rain_48h_obs", "unit": "mm", "field": "horas_48"},
        "72h": {"code": "rain_72h_obs", "unit": "mm", "field": "horas_72"},
    }

    def transform(
        self,
        raw_payload: dict,
        source_id: int,
        indicator_ids: dict,
        territory_id: int,
        raw_ingestion_id: str,
    ) -> List[dict]:
        """
        Transforma payload bruto em lista de measurements.

        Args:
            raw_payload: Payload bruto do MongoDB
            source_id: ID da fonte no PostgreSQL
            indicator_ids: Mapeamento {code -> id} dos indicadores
            territory_id: ID do território (Recife)
            raw_ingestion_id: ObjectId do documento RAW

        Returns:
            Lista de dicionários representando measurements
        """
        measurements = []
        collected_at = datetime.now(timezone.utc)

        data = raw_payload.get("data", {})

        # Processar cada intervalo de acumulação
        for interval, interval_data in data.items():
            if isinstance(interval_data, dict) and "error" in interval_data:
                logger.warning(
                    f"Skipping {interval} due to error: {interval_data['error']}",
                    extra={"interval": interval},
                )
                continue

            features = interval_data.get("features", [])

            if not features:
                logger.warning(
                    f"No features found for {interval}",
                    extra={"interval": interval},
                )
                continue

            # Obter mapeamento para este intervalo
            indicator_config = self.INDICATOR_MAPPING.get(interval)
            if not indicator_config:
                logger.warning(f"Unknown interval: {interval}")
                continue

            indicator_code = indicator_config["code"]
            unit = indicator_config["unit"]
            field_name = indicator_config["field"]

            # Verificar se indicador existe no banco
            if indicator_code not in indicator_ids:
                logger.warning(
                    f"Indicator {indicator_code} not found in database, skipping",
                    extra={"interval": interval, "indicator_code": indicator_code},
                )
                continue

            # Processar cada estação (feature)
            for feature in features:
                attributes = feature.get("attributes", {})
                geometry = feature.get("geometry", {})

                # Extrair informações da estação
                station_name = attributes.get("nome")
                station_code = attributes.get("codigo") or attributes.get("codigo_gmmc")
                municipality = attributes.get("municipio")
                latitude = attributes.get("latitude") or geometry.get("y")
                longitude = attributes.get("longitude") or geometry.get("x")

                # Timestamp da leitura - construir a partir de ultima_leitura + ultima_leitura_hora
                data_str = attributes.get("ultima_leitura")  # DD/MM/YYYY
                hora_str = attributes.get("ultima_leitura_hora")  # HH:MM:SS

                if not data_str or not hora_str:
                    logger.warning(
                        f"Missing timestamp components for station {station_name}",
                        extra={"station": station_name, "interval": interval},
                    )
                    continue

                # Parse timestamp
                try:
                    reference_time = self._parse_timestamp_from_components(data_str, hora_str)
                except ValueError as e:
                    logger.warning(
                        f"Failed to parse timestamp: {data_str} {hora_str}",
                        extra={"station": station_name, "error": str(e)},
                    )
                    continue

                # Estações desligadas reportam a última leitura antiga (ex.: 01/01/1900):
                # acumulados "24h" de dias atrás não representam a chuva atual.
                if reference_time < collected_at - timedelta(days=3):
                    continue

                # Valor de precipitação
                rainfall_value = attributes.get(field_name)

                # Skip se valor é nulo, -1 (sem dados) ou zero
                if rainfall_value is None or rainfall_value < 0:
                    continue

                try:
                    rainfall_value = float(rainfall_value)
                except (ValueError, TypeError):
                    logger.warning(
                        f"Invalid rainfall value: {rainfall_value}",
                        extra={"station": station_name, "interval": interval},
                    )
                    continue

                # Criar measurement
                measurement = {
                    "source_id": source_id,
                    "indicator_id": indicator_ids[indicator_code],
                    "territory_id": territory_id,
                    "reference_time": reference_time,
                    "collected_at": collected_at,
                    "value": rainfall_value,
                    "unit": unit,
                    "measurement_type": "observed",  # APAC fornece dados observados
                    "raw_ingestion_id": raw_ingestion_id,
                    "metadata": {
                        "station_name": station_name,
                        "station_code": station_code,
                        "municipality": municipality,
                        "latitude": latitude,
                        "longitude": longitude,
                        "interval": interval,
                        "source_field": field_name,
                    },
                }

                measurements.append(measurement)

        logger.info(
            f"Transformed {len(measurements)} APAC rainfall measurements",
            extra={
                "intervals": list(data.keys()),
                "total_measurements": len(measurements),
            },
        )

        return measurements

    @staticmethod
    def _parse_timestamp_from_components(data_str: str, hora_str: str) -> datetime:
        """
        Parse timestamp a partir dos componentes data + hora da APAC.

        Args:
            data_str: Data no formato DD/MM/YYYY
            hora_str: Hora no formato HH:MM:SS ou HH:MM

        Returns:
            datetime object com timezone UTC (convertido de America/Recife)
        """
        from zoneinfo import ZoneInfo

        # Limpar strings
        data_str = str(data_str).strip()
        hora_str = str(hora_str).strip()

        # Combinar data e hora
        timestamp_str = f"{data_str} {hora_str}"

        # Parse: DD/MM/YYYY HH:MM:SS ou DD/MM/YYYY HH:MM
        if hora_str.count(":") == 2:
            dt_naive = datetime.strptime(timestamp_str, "%d/%m/%Y %H:%M:%S")
        else:
            dt_naive = datetime.strptime(timestamp_str, "%d/%m/%Y %H:%M")

        # APAC data is in America/Recife timezone (UTC-3)
        # Convert to UTC for consistent storage
        dt_local = dt_naive.replace(tzinfo=ZoneInfo("America/Recife"))
        return dt_local.astimezone(ZoneInfo("UTC"))

    @staticmethod
    def _parse_timestamp(timestamp_str: str) -> datetime:
        """
        Parse timestamp de diferentes formatos possíveis.

        Formats esperados:
        - DD/MM/YYYY HH:MM
        - DD/MM/YYYY HH:MM:SS
        - ISO 8601: YYYY-MM-DDTHH:MM:SS
        - YYYY-MM-DD HH:MM:SS (duplicado pelo ArcGIS)
        - Unix timestamp (milliseconds)
        """
        if isinstance(timestamp_str, (int, float)):
            # Unix timestamp em millisegundos
            return datetime.fromtimestamp(timestamp_str / 1000)

        timestamp_str = str(timestamp_str).strip()

        # ArcGIS pode retornar timestamp duplicado: "2026-11-26 17:00:00 17:00:00"
        # Remover a duplicação pegando apenas a primeira parte
        parts = timestamp_str.split()
        if len(parts) == 4:  # Date Time Time Time (duplicado)
            timestamp_str = f"{parts[0]} {parts[1]}"

        # Formato brasileiro: DD/MM/YYYY HH:MM:SS ou DD/MM/YYYY HH:MM
        if "/" in timestamp_str:
            if timestamp_str.count(":") == 2:
                # Com segundos
                return datetime.strptime(timestamp_str, "%d/%m/%Y %H:%M:%S")
            else:
                # Sem segundos
                return datetime.strptime(timestamp_str, "%d/%m/%Y %H:%M")

        # Formato ISO com T
        if "T" in timestamp_str:
            return datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))

        # Formato YYYY-MM-DD HH:MM:SS (padrão SQL/ArcGIS)
        try:
            return datetime.strptime(timestamp_str, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            pass

        # Fallback: tentar ISO simples
        return datetime.fromisoformat(timestamp_str)

    @staticmethod
    def validate_payload(payload: dict) -> bool:
        """Valida se payload tem estrutura esperada."""
        try:
            data = payload.get("data", {})

            if not isinstance(data, dict):
                return False

            # Verifica se há pelo menos um intervalo com features
            has_valid_data = False
            for interval_data in data.values():
                if isinstance(interval_data, dict):
                    features = interval_data.get("features", [])
                    if isinstance(features, list) and len(features) > 0:
                        has_valid_data = True
                        break

            return has_valid_data

        except Exception as e:
            logger.error(f"Payload validation failed: {e}")
            return False
