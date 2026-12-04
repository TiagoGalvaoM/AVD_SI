"""
Conector para Portal de Dados Abertos do Recife.
Fonte oficial de casos notificados de dengue, chikungunya e zika.
"""
import httpx
import csv
import io
from datetime import datetime
from typing import Optional, List, Dict, Any
from app.ingestion.base import BaseConnector
from app.core.logging import get_logger

logger = get_logger(__name__)


class RecifeOpenDataConnector(BaseConnector):
    """
    Conector para Portal de Dados Abertos do Recife (CKAN).

    Fonte: https://dados.recife.pe.gov.br
    Dataset: casos-de-dengue-zika-e-chikungunya
    Atualização: Trimestral
    Cobertura: Recife-PE
    Período: 2014-presente
    """

    def __init__(self):
        super().__init__("recife_opendata")
        self.base_url = "https://dados.recife.pe.gov.br"
        self.package_id = "casos-de-dengue-zika-e-chikungunya"

        # Mapeamento de recursos por doença e ano
        # Será preenchido dinamicamente via API CKAN
        self.resources_map = {}

    async def fetch(self, year: int = 2024, diseases: Optional[List[str]] = None) -> Dict[str, Any]:
        """
        Busca dados de arboviroses do Portal de Dados Abertos do Recife.

        Args:
            year: Ano dos dados (padrão: 2024)
            diseases: Lista de doenças ['dengue', 'chikungunya', 'zika']
                     (padrão: todas)

        Returns:
            Dict com dados de cada doença
        """
        if diseases is None:
            diseases = ["dengue", "chikungunya", "zika"]

        self.logger.info(
            "Fetching Recife OpenData",
            extra={
                "year": year,
                "diseases": diseases,
                "package": self.package_id,
            },
        )

        # 1. Buscar metadados do dataset via CKAN API
        resources = await self._get_resources_metadata()

        # 2. Filtrar recursos por ano e doença
        target_resources = self._filter_resources(resources, year, diseases)

        if not target_resources:
            self.logger.warning(
                f"No resources found for year {year} and diseases {diseases}",
                extra={"year": year, "diseases": diseases}
            )
            return {
                "package_id": self.package_id,
                "year": year,
                "diseases": diseases,
                "data": {},
                "http_status": 404,
                "message": "No matching resources found"
            }

        # 3. Baixar e processar cada CSV
        results = {}
        for disease, resource in target_resources.items():
            try:
                csv_data = await self._fetch_csv(resource["url"])
                results[disease] = {
                    "resource_id": resource["id"],
                    "resource_name": resource["name"],
                    "url": resource["url"],
                    "records": csv_data,
                    "total_records": len(csv_data),
                }

                self.logger.info(
                    f"Fetched {disease} data",
                    extra={
                        "disease": disease,
                        "records": len(csv_data),
                        "year": year,
                    },
                )

            except Exception as e:
                self.logger.error(
                    f"Failed to fetch {disease} data",
                    extra={"disease": disease, "error": str(e)}
                )
                results[disease] = {"error": str(e)}

        return {
            "package_id": self.package_id,
            "year": year,
            "diseases": diseases,
            "data": results,
            "http_status": 200,
        }

    async def _get_resources_metadata(self) -> List[Dict[str, Any]]:
        """Busca metadados do dataset via CKAN API."""
        async with httpx.AsyncClient(timeout=30.0) as client:
            url = f"{self.base_url}/api/3/action/package_show"
            params = {"id": self.package_id}

            response = await client.get(url, params=params)
            response.raise_for_status()

            data = response.json()
            if not data.get("success"):
                raise ValueError(f"CKAN API returned success=False: {data}")

            return data["result"]["resources"]

    def _filter_resources(
        self,
        resources: List[Dict[str, Any]],
        year: int,
        diseases: List[str]
    ) -> Dict[str, Dict[str, str]]:
        """
        Filtra recursos por ano e doença.

        Returns:
            Dict {disease_name: {id, name, url}}
        """
        result = {}

        for disease in diseases:
            # Normalizar nome da doença
            if disease == "dengue":
                pattern = ["Dengue", "dengue", f"{year}"]
            elif disease == "chikungunya":
                pattern = ["Chikungunya", "chikungunya", "chikon", f"{year}"]
            elif disease == "zika":
                pattern = ["Zika", "zika", f"{year}"]
            else:
                continue

            # Buscar recurso que contenha todos os padrões
            for resource in resources:
                name = resource.get("name", "")
                # Verificar se contém o ano E a doença
                if str(year) in name and any(p in name for p in pattern[:2]):
                    result[disease] = {
                        "id": resource["id"],
                        "name": resource["name"],
                        "url": resource["url"],
                    }
                    break

        return result

    async def _fetch_csv(self, url: str) -> List[Dict[str, Any]]:
        """
        Baixa e parseia CSV.

        Args:
            url: URL do arquivo CSV

        Returns:
            Lista de dicts (cada linha do CSV)
        """
        async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
            response = await client.get(url)
            response.raise_for_status()

            # Decodificar CSV (geralmente latin-1 ou utf-8)
            try:
                content = response.content.decode("utf-8")
            except UnicodeDecodeError:
                content = response.content.decode("latin-1")

            # Parsear CSV com delimiter ';'
            reader = csv.DictReader(io.StringIO(content), delimiter=";")
            records = list(reader)

            return records

    def get_reference_period(self, payload: dict) -> tuple[datetime, datetime]:
        """
        Extrai período de referência dos dados.

        Para dados do Recife, usamos o ano solicitado.
        """
        year = payload.get("year", datetime.now().year)

        start = datetime(year, 1, 1)
        end = datetime(year, 12, 31, 23, 59, 59)

        return start, end

    def get_transformer(self):
        """Retorna transformador específico para dados do Recife."""
        from app.transformation.recife_opendata_transformer import RecifeOpenDataTransformer

        return RecifeOpenDataTransformer()
