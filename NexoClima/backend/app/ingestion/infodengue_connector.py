"""
Conector para InfoDengue API.
API de dados epidemiológicos de dengue, zika e chikungunya.

Documentação: https://info.dengue.mat.br/services/api
Os dados são publicados por semana epidemiológica (SE). As semanas mais
recentes sofrem atraso de notificação; por isso o InfoDengue publica também
`casos_est` (nowcasting), que corrige esse atraso. As SEs recentes são
revisadas a cada atualização, então o pipeline deve sobrescrever valores.
"""
import httpx
from datetime import datetime, timedelta, timezone
from app.ingestion.base import BaseConnector
from app.core.logging import get_logger

logger = get_logger(__name__)

RECIFE_GEOCODE = "2611606"
DISEASES = ["dengue", "chikungunya", "zika"]


def epiweek(date: datetime) -> tuple[int, int]:
    """
    Semana epidemiológica (padrão MS/CDC): semanas começam no domingo e a SE 1
    é a que contém o primeiro sábado do ano (ou seja, ≥ 4 dias no ano novo).
    Retorna (ano_epi, semana).
    """
    d = date.date() if isinstance(date, datetime) else date
    # Domingo que inicia a semana de `d`
    start = d - timedelta(days=(d.weekday() + 1) % 7)
    # A semana pertence ao ano do seu sábado (meio da semana pelo padrão CDC = quarta)
    year = (start + timedelta(days=3)).year
    jan4 = datetime(year, 1, 4).date()
    first_start = jan4 - timedelta(days=(jan4.weekday() + 1) % 7)
    return year, (start - first_start).days // 7 + 1


def epiweek_start(year: int, week: int) -> datetime:
    """Domingo que inicia a SE `week` do ano epidemiológico `year` (UTC, 00:00)."""
    jan4 = datetime(year, 1, 4, tzinfo=timezone.utc)
    first_start = jan4 - timedelta(days=(jan4.weekday() + 1) % 7)
    return first_start + timedelta(weeks=week - 1)


class InfoDengueConnector(BaseConnector):
    """Conector para API InfoDengue (info.dengue.mat.br)."""

    def __init__(self):
        super().__init__("infodengue")
        self.base_url = "https://info.dengue.mat.br/api"
        self.geocode = RECIFE_GEOCODE
        self.diseases = DISEASES

    async def fetch(
        self,
        weeks_back: int = 52,
        start_year: int | None = None,
    ) -> dict:
        """
        Busca dados epidemiológicos da API InfoDengue até a semana atual.

        Args:
            weeks_back: Semanas para trás a partir de hoje (ignorado se start_year).
            start_year: Se informado, busca desde a SE 1 deste ano (carga histórica).
        """
        now = datetime.now(timezone.utc)
        end_year, end_week = epiweek(now)
        if start_year:
            ini_year, ini_week = start_year, 1
        else:
            ini_year, ini_week = epiweek(now - timedelta(weeks=weeks_back))

        period = {
            "start": f"{ini_year}{ini_week:02d}",
            "end": f"{end_year}{end_week:02d}",
        }
        self.logger.info(
            "Fetching InfoDengue data for Recife",
            extra={"geocode": self.geocode, "period": period},
        )

        endpoint = f"{self.base_url}/alertcity"
        results: dict = {}
        async with httpx.AsyncClient(timeout=60.0) as client:
            for disease in self.diseases:
                params = {
                    "geocode": self.geocode,
                    "disease": disease,
                    "format": "json",
                    "ew_start": ini_week,
                    "ew_end": end_week,
                    "ey_start": ini_year,
                    "ey_end": end_year,
                }
                try:
                    response = await client.get(endpoint, params=params)
                    response.raise_for_status()
                    data = response.json()
                    results[disease] = data
                    self.logger.info(
                        f"InfoDengue data fetched for {disease}",
                        extra={"disease": disease, "records": len(data)},
                    )
                except (httpx.HTTPError, ValueError) as e:
                    self.logger.error(
                        f"Failed to fetch {disease} data from InfoDengue",
                        extra={"disease": disease, "error": str(e)},
                    )
                    results[disease] = {"error": str(e)}

        return {
            "endpoint": endpoint,
            "params": {
                "geocode": self.geocode,
                "diseases": self.diseases,
                "period": period,
            },
            "data": results,
            "http_status": 200,
        }

    def get_reference_period(self, payload: dict) -> tuple[datetime, datetime]:
        """Extrai período de referência (datas de início da primeira/última SE)."""
        starts = [
            r["data_iniSE"]
            for records in payload.get("data", {}).values()
            if isinstance(records, list)
            for r in records
            if isinstance(r.get("data_iniSE"), (int, float))
        ]
        if not starts:
            now = datetime.now(timezone.utc)
            return now - timedelta(weeks=52), now
        return (
            datetime.fromtimestamp(min(starts) / 1000, tz=timezone.utc),
            datetime.fromtimestamp(max(starts) / 1000, tz=timezone.utc),
        )

    def get_transformer(self):
        from app.transformation.infodengue_transformer import InfoDengueTransformer

        return InfoDengueTransformer()
