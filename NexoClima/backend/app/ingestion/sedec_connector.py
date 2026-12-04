"""
Connector para dados da SEDEC (Secretaria de Defesa Civil) do Recife.

Fonte: Portal de Dados Abertos do Recife
Dataset: Registro de Atendimentos da Defesa Civil
Dados: Atendimentos, áreas de risco, vistorias, colocação de lonas
"""
import pandas as pd
import httpx
from datetime import datetime
from typing import Dict, List, Any
from app.core.logging import get_logger

logger = get_logger(__name__)


class SEDECConnector:
    """Conector para dados da SEDEC Recife - Defesa Civil."""

    BASE_URL = "https://dados.recife.pe.gov.br"
    PACKAGE_ID = "registro-de-atendimentos-da-defesa-civil"

    async def fetch(self, year: int = 2024) -> Dict[str, Any]:
        """
        Busca dados de atendimentos da SEDEC para um ano específico.

        Args:
            year: Ano dos dados (2020-2025)

        Returns:
            Dicionário com metadados e dados brutos
        """
        try:
            # Buscar metadados do package para obter URL do CSV
            async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
                metadata_url = f"{self.BASE_URL}/api/3/action/package_show?id={self.PACKAGE_ID}"
                response = await client.get(metadata_url)
                response.raise_for_status()
                metadata = response.json()

                if not metadata.get("success"):
                    raise Exception("Falha ao buscar metadados do dataset SEDEC")

                # Encontrar recurso do ano solicitado
                csv_url = None
                for resource in metadata["result"]["resources"]:
                    if str(year) in resource["name"] and resource["format"] == "CSV":
                        csv_url = resource["url"]
                        break

                if not csv_url:
                    raise Exception(f"CSV não encontrado para o ano {year}")

                logger.info(f"Downloading SEDEC data from: {csv_url}")

                # Baixar CSV
                csv_response = await client.get(csv_url)
                csv_response.raise_for_status()

                # Ler CSV com pandas
                from io import StringIO
                df = pd.read_csv(
                    StringIO(csv_response.text),
                    sep=";",
                    encoding="utf-8",
                    low_memory=False
                )

                logger.info(f"Loaded {len(df)} SEDEC records for year {year}")

                return {
                    "source": "SEDEC Recife",
                    "year": year,
                    "total_records": len(df),
                    "columns": list(df.columns),
                    "data": df,
                    "fetched_at": datetime.utcnow().isoformat(),
                }

        except Exception as e:
            logger.error(f"Error fetching SEDEC data: {e}")
            raise

    def transform(self, raw_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Transforma dados brutos da SEDEC em medições estruturadas.

        Métricas extraídas:
        - sedec_atendimentos_total: Total de atendimentos por data
        - sedec_atendimentos_por_risco: Atendimentos agregados por grau de risco (R2, R3, R4)
        - sedec_areas_risco_R2/R3/R4: Contagem de ocorrências por nível de risco

        Args:
            raw_data: Dados brutos retornados por fetch()

        Returns:
            Lista de medições estruturadas
        """
        df = raw_data["data"]
        year = raw_data["year"]
        measurements = []

        # Limpeza de dados
        df["Data"] = pd.to_datetime(df["Data"], errors="coerce")
        df["Grau_de_Risco"] = df["Grau_de_Risco"].fillna("")
        df["Bairro"] = df["Bairro"].fillna("Desconhecido")
        df["Regional"] = df["Regional"].fillna("Desconhecida")

        # Remover linhas sem data válida
        df = df.dropna(subset=["Data"])

        # 1. AGREGAÇÃO DIÁRIA - Total de atendimentos
        daily_counts = df.groupby(df["Data"].dt.date).size().reset_index(name="count")

        for _, row in daily_counts.iterrows():
            measurements.append({
                "indicator_code": "sedec_atendimentos_total",
                "value": float(row["count"]),
                "unit": "atendimentos",
                "reference_time": datetime.combine(row["Data"], datetime.min.time()),
                "metadata": {
                    "year": year,
                    "source": "SEDEC Recife",
                    "measurement_type": "count",
                }
            })

        # 2. AGREGAÇÃO POR GRAU DE RISCO - Diário
        risk_levels = ["R2", "R3", "R4"]
        for risk in risk_levels:
            risk_df = df[df["Grau_de_Risco"] == risk]
            if len(risk_df) == 0:
                continue

            daily_risk = risk_df.groupby(risk_df["Data"].dt.date).size().reset_index(name="count")

            for _, row in daily_risk.iterrows():
                measurements.append({
                    "indicator_code": f"sedec_areas_risco_{risk.lower()}",
                    "value": float(row["count"]),
                    "unit": "ocorrências",
                    "reference_time": datetime.combine(row["Data"], datetime.min.time()),
                    "metadata": {
                        "year": year,
                        "risk_level": risk,
                        "source": "SEDEC Recife",
                        "measurement_type": "count",
                    }
                })

        # 3. AGREGAÇÃO POR BAIRRO - Mensal (para mapa)
        df["YearMonth"] = df["Data"].dt.to_period("M")
        monthly_neighborhood = df.groupby(["YearMonth", "Bairro", "Grau_de_Risco"]).size().reset_index(name="count")

        for _, row in monthly_neighborhood.iterrows():
            if row["Grau_de_Risco"] == "":
                continue

            # Converter YearMonth para datetime (primeiro dia do mês)
            period_date = row["YearMonth"].to_timestamp().tz_localize('UTC')

            measurements.append({
                "indicator_code": "sedec_atendimentos_bairro",
                "value": float(row["count"]),
                "unit": "atendimentos",
                "reference_time": period_date,
                "metadata": {
                    "year": year,
                    "neighborhood": row["Bairro"],
                    "risk_level": row["Grau_de_Risco"],
                    "source": "SEDEC Recife",
                    "measurement_type": "count_by_neighborhood",
                }
            })

        # 4. AGREGAÇÃO POR REGIONAL (Distrito Administrativo) - Mensal
        monthly_regional = df.groupby(["YearMonth", "Regional", "Grau_de_Risco"]).size().reset_index(name="count")

        for _, row in monthly_regional.iterrows():
            if row["Grau_de_Risco"] == "":
                continue

            period_date = row["YearMonth"].to_timestamp().tz_localize('UTC')

            measurements.append({
                "indicator_code": "sedec_atendimentos_regional",
                "value": float(row["count"]),
                "unit": "atendimentos",
                "reference_time": period_date,
                "metadata": {
                    "year": year,
                    "regional": row["Regional"],
                    "risk_level": row["Grau_de_Risco"],
                    "source": "SEDEC Recife",
                    "measurement_type": "count_by_regional",
                }
            })

        logger.info(f"Transformed {len(measurements)} measurements from SEDEC data")

        return measurements
