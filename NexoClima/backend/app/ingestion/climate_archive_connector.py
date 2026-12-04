"""
Conector para série histórica diária de clima (Open-Meteo Historical Weather API).

Fonte: https://open-meteo.com/en/docs/historical-weather-api
Base: reanálise ERA5/ERA5-Land (ECMWF), resolução ~9-25 km, disponível desde 1940
com atraso de ~5 dias. Sem necessidade de chave de API.

É a série que permite comparar chuva e casos de arboviroses ao longo de vários
anos — algo que as estações APAC (tempo quase real) e a previsão do Open-Meteo
não cobrem.

Limitação: reanálise em grade subestima pancadas convectivas locais; serve bem
para padrões semanais/sazonais, não para volumes pontuais de um bairro.
"""
import asyncio
import httpx
from datetime import date, datetime, timedelta, timezone
from app.ingestion.base import BaseConnector
from app.core.config import settings

DAILY_VARS = [
    "precipitation_sum",
    "temperature_2m_mean",
    "temperature_2m_max",
    "relative_humidity_2m_mean",
]


class ClimateArchiveConnector(BaseConnector):
    """Série diária histórica para Recife."""

    BASE_URL = "https://archive-api.open-meteo.com/v1/archive"

    def __init__(self):
        super().__init__("open_meteo_archive")

    async def fetch(self, start: date | None = None, end: date | None = None) -> dict:
        end = end or (datetime.now(timezone.utc).date() - timedelta(days=2))
        start = start or (end - timedelta(days=60))
        params = {
            "latitude": settings.recife_latitude,
            "longitude": settings.recife_longitude,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "daily": ",".join(DAILY_VARS),
            "timezone": "America/Recife",
        }
        # A API pública devolve 500 de forma intermitente para janelas longas e
        # combinações de variáveis: busca por ano e por variável, com retentativa.
        # Chuva é obrigatória; as demais variáveis são opcionais (ficam None).
        daily: dict[str, list] = {"time": [], **{v: [] for v in DAILY_VARS}}
        async with httpx.AsyncClient(timeout=120.0) as client:
            chunk_start = start
            while chunk_start <= end:
                chunk_end = min(date(chunk_start.year, 12, 31), end)
                window = {**params, "start_date": chunk_start.isoformat(), "end_date": chunk_end.isoformat()}
                n_days = (chunk_end - chunk_start).days + 1
                for var in DAILY_VARS:
                    try:
                        chunk = await self._get_with_retry(client, {**window, "daily": var})
                    except (httpx.HTTPError, ValueError):
                        if var == "precipitation_sum":
                            raise
                        self.logger.warning(f"Skipping {var} for {chunk_start.year}")
                        chunk = {}
                    values = chunk.get(var) or [None] * n_days
                    daily[var].extend(values[:n_days] + [None] * (n_days - len(values)))
                daily["time"].extend(
                    (chunk_start + timedelta(days=i)).isoformat() for i in range(n_days)
                )
                chunk_start = chunk_end + timedelta(days=1)
        data = {"daily": daily}

        self.logger.info("Open-Meteo archive fetched", extra={"days": len(daily["time"])})
        return {
            "endpoint": self.BASE_URL,
            "params": params,
            "data": data,
            "http_status": 200,
        }

    async def _get_with_retry(self, client: httpx.AsyncClient, params: dict, attempts: int = 6) -> dict:
        """A API pública oscila (500 / corpo vazio): tenta novamente com backoff."""
        for attempt in range(attempts):
            try:
                response = await client.get(self.BASE_URL, params=params)
                response.raise_for_status()
                return response.json().get("daily", {})
            except (httpx.HTTPError, ValueError) as e:
                if attempt == attempts - 1:
                    raise
                self.logger.warning(f"Archive retry {attempt + 1} ({params['start_date']}): {e}")
                await asyncio.sleep(min(2 ** attempt, 10))
        return {}

    def get_reference_period(self, payload: dict) -> tuple[datetime, datetime]:
        p = payload["params"]
        return (
            datetime.fromisoformat(p["start_date"]).replace(tzinfo=timezone.utc),
            datetime.fromisoformat(p["end_date"]).replace(tzinfo=timezone.utc),
        )

    def get_transformer(self):
        from app.transformation.climate_archive_transformer import ClimateArchiveTransformer

        return ClimateArchiveTransformer()
