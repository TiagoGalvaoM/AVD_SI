"""
Transformer para dados do Portal de Dados Abertos do Recife.
Transforma registros CSV em medições padronizadas.
"""
from datetime import datetime
from app.ingestion.infodengue_connector import epiweek_start
from typing import List, Dict, Any, Optional
from app.core.logging import get_logger

logger = get_logger(__name__)


class RecifeOpenDataTransformer:
    """
    Transforma dados de arboviroses do Portal de Dados Abertos do Recife.

    Entrada: CSV com 127 campos (casos notificados)
    Saída: Measurements por semana epidemiológica e bairro
    """

    # Classificação final (CLASSI_FIN), dicionário SINAN Online (2014+). Ver
    # app/ingestion/recife_arbo_microdata.py. Antes de 03/12/2026 este transformador
    # contava o código 5 (descartado) como confirmado e o 13 (chikungunya) como descartado.
    CONFIRMED = {"dengue": {"10", "11", "12"}, "chikungunya": {"13"}, "zika": {"1"}}
    DISCARDED = {"dengue": {"5"}, "chikungunya": {"5"}, "zika": {"2"}}

    # Mapeamento de evolução (EVOLUCAO)
    EVOLUTION_MAP = {
        "1": "cura",
        "2": "obito_doenca",
        "3": "obito_outras_causas",
        "9": "ignorado",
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
        Transforma payload RAW em medições agregadas.

        Estratégia:
        - Agregar por semana epidemiológica
        - Contar casos por distrito sanitário e bairro
        - Separar casos confirmados/descartados
        - Preservar metadados (bairros, classificação, evolução)

        Args:
            raw_payload: Dados RAW do conector
            source_id: ID da fonte de dados
            indicator_ids: Mapeamento {code -> id} dos indicadores
            territory_id: ID do território (Recife)
            raw_ingestion_id: ID do documento RAW no MongoDB

        Returns:
            Lista de measurements prontas para INSERT
        """
        measurements = []
        collected_at = datetime.utcnow()

        # Obter dados por doença
        data = raw_payload.get("data", {})
        year = raw_payload.get("year", datetime.now().year)

        for disease, disease_data in data.items():
            if "error" in disease_data or "records" not in disease_data:
                logger.warning(
                    f"Skipping {disease} - no valid data",
                    extra={"disease": disease}
                )
                continue

            records = disease_data["records"]

            # Agregar por semana epidemiológica
            weekly_aggregations = self._aggregate_by_week(records, disease)

            # Converter agregações em measurements
            disease_measurements = self._create_measurements(
                weekly_aggregations,
                disease,
                source_id,
                indicator_ids,
                territory_id,
                raw_ingestion_id,
                collected_at,
                year
            )

            measurements.extend(disease_measurements)

        logger.info(
            "Transformed Recife OpenData",
            extra={
                "total_measurements": len(measurements),
                "diseases": list(data.keys()),
            }
        )

        return measurements

    def _aggregate_by_week(
        self,
        records: List[Dict[str, Any]],
        disease: str
    ) -> Dict[str, Dict[str, Any]]:
        """
        Agrega registros por semana epidemiológica.

        Returns:
            Dict {epiweek: {confirmed, discarded, total, districts, neighborhoods, ...}}
        """
        aggregations = {}

        for record in records:
            # Semana epidemiológica (formato YYYYWW)
            epiweek = record.get("SEM_NOT", "").strip()
            if not epiweek or len(epiweek) != 6:
                continue

            # Classificação final
            classi_fin = record.get("CLASSI_FIN", "").strip()
            if classi_fin.endswith(".0"):
                classi_fin = classi_fin[:-2]
            confirmed = classi_fin in self.CONFIRMED.get(disease, set())
            discarded = classi_fin in self.DISCARDED.get(disease, set())

            # Inicializar agregação da semana
            if epiweek not in aggregations:
                aggregations[epiweek] = {
                    "total": 0,
                    "confirmed": 0,
                    "discarded": 0,
                    "inconclusive": 0,
                    "deaths": 0,
                    "cured": 0,
                    "districts": set(),
                    "neighborhoods": set(),
                    # contagens por território: {código/nome: {total, confirmed, discarded}}
                    "by_district": {},
                    "by_neighborhood": {},
                }

            agg = aggregations[epiweek]

            # Contadores gerais
            agg["total"] += 1

            # Classificação
            if confirmed:
                agg["confirmed"] += 1
            elif discarded:
                agg["discarded"] += 1
            elif classi_fin == "8":
                agg["inconclusive"] += 1

            # Evolução
            evolucao = record.get("EVOLUCAO", "").strip()
            if evolucao == "1":
                agg["cured"] += 1
            elif evolucao == "2":
                agg["deaths"] += 1

            # Território (contagem por distrito sanitário e bairro de residência)
            status = (
                "confirmed" if confirmed
                else "discarded" if discarded
                else None
            )
            distrito = record.get("ID_DISTRIT", "").strip()
            if distrito:
                agg["districts"].add(distrito)
                self._count(agg["by_district"], distrito, status)

            bairro = record.get("NM_BAIRRO", "").strip()
            if bairro:
                agg["neighborhoods"].add(bairro)
                self._count(agg["by_neighborhood"], bairro, status)

        # Converter sets para listas
        for epiweek in aggregations:
            aggregations[epiweek]["districts"] = list(aggregations[epiweek]["districts"])
            aggregations[epiweek]["neighborhoods"] = list(aggregations[epiweek]["neighborhoods"])

        return aggregations

    @staticmethod
    def _count(bucket: Dict[str, Dict[str, int]], key: str, status: Optional[str]) -> None:
        c = bucket.setdefault(key, {"total": 0, "confirmed": 0, "discarded": 0})
        c["total"] += 1
        if status:
            c[status] += 1

    def _create_measurements(
        self,
        aggregations: Dict[str, Dict[str, Any]],
        disease: str,
        source_id: int,
        indicator_ids: dict,
        territory_id: int,
        raw_ingestion_id: str,
        collected_at: datetime,
        year: int
    ) -> List[dict]:
        """
        Converte agregações em measurements.

        Para cada semana epidemiológica, cria:
        - {disease}_casos_notificados (total)
        - {disease}_casos_confirmados
        - {disease}_casos_descartados
        - {disease}_obitos
        """
        measurements = []

        # Prefixo do indicador (dengue, chik, zika)
        prefix = "dengue" if disease == "dengue" else disease[:4]

        for epiweek, agg in aggregations.items():
            # Converter semana epidemiológica para datetime
            # Formato: YYYYWW -> primeiro dia da semana
            try:
                year_str = epiweek[:4]
                week_str = epiweek[4:6]
                # início da SE pelo calendário epidemiológico (domingo), igual ao InfoDengue
                reference_time = epiweek_start(int(year_str), int(week_str))
            except ValueError:
                logger.warning(
                    f"Invalid epiweek format: {epiweek}",
                    extra={"epiweek": epiweek, "disease": disease}
                )
                continue

            # Metadados comuns
            base_metadata = {
                "epiweek": epiweek,
                "disease": disease,
                "districts": agg["districts"],
                "neighborhoods": agg["neighborhoods"][:20],  # Limitar para não ficar muito grande
                "source": "recife_opendata",
            }

            def by(field: str, key: str) -> Dict[str, int]:
                return {k: v[key] for k, v in agg[field].items() if v[key]}

            # Criar medições para cada métrica (com a contagem real por distrito/bairro)
            metrics = [
                (f"{prefix}_casos_notificados", agg["total"], "cases", {
                    "confirmed": agg["confirmed"], "discarded": agg["discarded"],
                    "by_district": by("by_district", "total"), "by_neighborhood": by("by_neighborhood", "total"),
                }),
                (f"{prefix}_casos_confirmados", agg["confirmed"], "cases", {
                    "classification": "confirmed",
                    "by_district": by("by_district", "confirmed"), "by_neighborhood": by("by_neighborhood", "confirmed"),
                }),
                (f"{prefix}_casos_descartados", agg["discarded"], "cases", {
                    "classification": "discarded",
                    "by_district": by("by_district", "discarded"),
                }),
            ]

            # Adicionar óbitos se houver
            if agg["deaths"] > 0:
                metrics.append((f"{prefix}_obitos", agg["deaths"], "deaths", {"evolution": "death"}))

            for indicator_code, value, unit, extra_metadata in metrics:
                # Verificar se indicador existe
                if indicator_code not in indicator_ids:
                    logger.warning(
                        f"Indicator not found, skipping: {indicator_code}",
                        extra={"indicator_code": indicator_code}
                    )
                    continue

                measurements.append({
                    "source_id": source_id,
                    "indicator_id": indicator_ids[indicator_code],
                    "territory_id": territory_id,
                    "reference_time": reference_time,
                    "collected_at": collected_at,
                    "value": float(value),
                    "unit": unit,
                    "measurement_type": "observed",
                    "raw_ingestion_id": raw_ingestion_id,
                    "metadata": {
                        **base_metadata,
                        **extra_metadata,
                    }
                })

        return measurements

    def _get_indicator_code(self, disease: str, metric: str) -> str:
        """Gera código do indicador."""
        prefix = "dengue" if disease == "dengue" else disease[:4]
        return f"{prefix}_{metric}"
