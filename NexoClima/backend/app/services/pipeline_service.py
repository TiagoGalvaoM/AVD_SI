"""
Serviço principal do pipeline de dados.
Orquestra: Ingestão → RAW → Transformação → CURATED
"""
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from app.core.logging import get_logger
from app.core.config import settings
from app.domain.models import DataSource, Indicator, Territory, Measurement, PipelineRun
import uuid

logger = get_logger(__name__)


class PipelineService:
    """Serviço de execução do pipeline de dados."""

    def __init__(self, db_session: AsyncSession, mongodb_collection):
        self.db = db_session
        self.mongodb_collection = mongodb_collection

    async def run_weather_pipeline(self) -> dict:
        """
        Executa pipeline completo para fonte Open-Meteo:
        1. Ingestão (fetch API)
        2. Armazenamento RAW (MongoDB)
        3. Transformação
        4. Armazenamento CURATED (PostgreSQL)
        """
        from app.ingestion.weather_connector import WeatherConnector

        connector = WeatherConnector()
        run_id = uuid.uuid4()
        start_time = datetime.now(timezone.utc)

        # Busca fonte no banco
        result = await self.db.execute(
            select(DataSource).where(DataSource.name == connector.source_name)
        )
        source = result.scalar_one_or_none()

        if not source:
            logger.error(f"Source {connector.source_name} not found in database")
            raise ValueError(f"Source {connector.source_name} not found")

        # Cria registro de pipeline run
        pipeline_run = PipelineRun(
            id=run_id,
            source_id=source.id,
            started_at=start_time,
            status="running",
            pipeline_version=settings.pipeline_version,
        )
        self.db.add(pipeline_run)
        await self.db.commit()

        try:
            # 1. INGESTÃO
            logger.info(f"Starting ingestion for {connector.source_name}")
            fetch_result = await connector.fetch()

            # 2. RAW STORAGE
            raw_ingestion_id = await connector.save_raw(
                mongodb_collection=self.mongodb_collection,
                payload=fetch_result,
                endpoint=fetch_result["endpoint"],
                request_params=fetch_result["params"],
                http_status=fetch_result["http_status"],
            )

            if not raw_ingestion_id:
                logger.info("Duplicate payload detected, skipping transformation")
                pipeline_run.status = "success"
                pipeline_run.finished_at = datetime.now(timezone.utc)
                pipeline_run.duration_seconds = (
                    pipeline_run.finished_at - start_time
                ).total_seconds()
                pipeline_run.raw_records = 0
                pipeline_run.processed_records = 0
                await self.db.commit()
                return {
                    "run_id": str(run_id),
                    "status": "skipped",
                    "reason": "duplicate_payload",
                }

            # 3. TRANSFORMAÇÃO
            logger.info("Starting transformation")
            transformer = connector.get_transformer()

            # Valida payload
            if not transformer.validate_payload(fetch_result):
                raise ValueError("Invalid payload structure")

            # Busca IDs necessários
            indicator_ids = await self._get_indicator_ids()
            territory = await self._get_recife_territory()

            if not territory:
                raise ValueError("Recife territory not found in database")

            # Transforma
            measurements_data = transformer.transform(
                raw_payload=fetch_result,
                source_id=source.id,
                indicator_ids=indicator_ids,
                territory_id=territory.id,
                raw_ingestion_id=raw_ingestion_id,
            )

            # 4. CURATED STORAGE
            logger.info(f"Persisting {len(measurements_data)} measurements")
            processed_count = await self._upsert_measurements(measurements_data)

            # Atualiza pipeline run
            end_time = datetime.now(timezone.utc)
            pipeline_run.status = "success"
            pipeline_run.finished_at = end_time
            pipeline_run.duration_seconds = (end_time - start_time).total_seconds()
            pipeline_run.raw_records = len(measurements_data)
            pipeline_run.processed_records = processed_count
            pipeline_run.error_records = 0

            await self.db.commit()

            logger.info(
                "Pipeline completed successfully",
                extra={
                    "run_id": str(run_id),
                    "processed": processed_count,
                    "duration": pipeline_run.duration_seconds,
                },
            )

            return {
                "run_id": str(run_id),
                "status": "success",
                "processed_records": processed_count,
                "duration_seconds": pipeline_run.duration_seconds,
            }

        except Exception as e:
            logger.error(f"Pipeline failed: {e}", exc_info=True)

            # Atualiza pipeline run como erro
            pipeline_run.status = "error"
            pipeline_run.finished_at = datetime.now(timezone.utc)
            pipeline_run.duration_seconds = (
                pipeline_run.finished_at - start_time
            ).total_seconds()
            pipeline_run.error_message = str(e)

            await self.db.commit()

            raise

    async def run_infodengue_pipeline(
        self, weeks_back: int = 12, start_year: Optional[int] = None
    ) -> dict:
        """
        Pipeline InfoDengue (dengue, chikungunya, zika - Recife).
        Por padrão reprocessa as últimas 12 SEs, que são revisadas pelo nowcasting.
        Use start_year para carga histórica.
        """
        from app.ingestion.infodengue_connector import InfoDengueConnector

        return await self.run_connector_pipeline(
            InfoDengueConnector(), weeks_back=weeks_back, start_year=start_year
        )

    async def run_climate_archive_pipeline(self, start=None, end=None) -> dict:
        """Pipeline da série histórica diária de clima (Open-Meteo Archive/ERA5)."""
        from app.ingestion.climate_archive_connector import ClimateArchiveConnector

        return await self.run_connector_pipeline(ClimateArchiveConnector(), start=start, end=end)

    async def run_connector_pipeline(self, connector, **fetch_kwargs) -> dict:
        """
        Pipeline genérico: fetch → RAW (MongoDB) → transform → CURATED (Postgres).
        O conector deve expor fetch(**kwargs), save_raw() e get_transformer();
        o transformador, validate_payload() e transform().
        """
        run_id = uuid.uuid4()
        start_time = datetime.now(timezone.utc)

        result = await self.db.execute(
            select(DataSource).where(DataSource.name == connector.source_name)
        )
        source = result.scalar_one_or_none()
        if not source:
            raise ValueError(f"Source {connector.source_name} not found")

        pipeline_run = PipelineRun(
            id=run_id,
            source_id=source.id,
            started_at=start_time,
            status="running",
            pipeline_version=settings.pipeline_version,
        )
        self.db.add(pipeline_run)
        await self.db.commit()

        def finish(status: str, raw: int = 0, processed: int = 0, error: str | None = None):
            pipeline_run.status = status
            pipeline_run.finished_at = datetime.now(timezone.utc)
            pipeline_run.duration_seconds = (pipeline_run.finished_at - start_time).total_seconds()
            pipeline_run.raw_records = raw
            pipeline_run.processed_records = processed
            pipeline_run.error_message = error

        try:
            fetch_result = await connector.fetch(**fetch_kwargs)
            raw_ingestion_id = await connector.save_raw(
                mongodb_collection=self.mongodb_collection,
                payload=fetch_result,
                endpoint=fetch_result["endpoint"],
                request_params=fetch_result["params"],
                http_status=fetch_result["http_status"],
            )
            if not raw_ingestion_id:
                finish("success")
                await self.db.commit()
                return {"run_id": str(run_id), "status": "skipped", "reason": "duplicate_payload"}

            transformer = connector.get_transformer()
            if not transformer.validate_payload(fetch_result):
                raise ValueError("Invalid payload structure")

            territory = await self._get_recife_territory()
            if not territory:
                raise ValueError("Recife territory not found in database")

            measurements_data = transformer.transform(
                raw_payload=fetch_result,
                source_id=source.id,
                indicator_ids=await self._get_indicator_ids(),
                territory_id=territory.id,
                raw_ingestion_id=raw_ingestion_id,
            )
            processed = await self._upsert_measurements(measurements_data)
            finish("success", len(measurements_data), processed)
            await self.db.commit()
            logger.info(
                f"{connector.source_name} pipeline completed",
                extra={"run_id": str(run_id), "processed": processed},
            )
            return {
                "run_id": str(run_id),
                "status": "success",
                "processed_records": processed,
                "duration_seconds": pipeline_run.duration_seconds,
            }
        except Exception as e:
            logger.error(f"{connector.source_name} pipeline failed: {e}", exc_info=True)
            await self.db.rollback()
            finish("error", error=str(e)[:2000])
            self.db.add(pipeline_run)
            await self.db.commit()
            raise

    async def run_apac_pipeline(self, intervals: Optional[list] = None) -> dict:
        """
        Executa pipeline completo para fonte APAC:
        1. Ingestão (fetch ArcGIS REST API)
        2. Armazenamento RAW (MongoDB)
        3. Transformação
        4. Armazenamento CURATED (PostgreSQL)

        Args:
            intervals: Lista de intervalos para coletar (ex: ["1h", "24h"]).
                      Se None, coleta todos os intervalos disponíveis.
        """
        from app.ingestion.apac_connector import APACConnector

        connector = APACConnector()
        run_id = uuid.uuid4()
        start_time = datetime.now(timezone.utc)

        # Busca fonte no banco
        result = await self.db.execute(
            select(DataSource).where(DataSource.name == connector.source_name)
        )
        source = result.scalar_one_or_none()

        if not source:
            logger.error(f"Source {connector.source_name} not found in database")
            raise ValueError(f"Source {connector.source_name} not found")

        # Cria registro de pipeline run
        pipeline_run = PipelineRun(
            id=run_id,
            source_id=source.id,
            started_at=start_time,
            status="running",
            pipeline_version=settings.pipeline_version,
        )
        self.db.add(pipeline_run)
        await self.db.commit()

        try:
            # 1. INGESTÃO
            logger.info(f"Starting ingestion for {connector.source_name} (intervals={intervals})")
            fetch_result = await connector.fetch(intervals=intervals)

            # 2. RAW STORAGE
            raw_ingestion_id = await connector.save_raw(
                mongodb_collection=self.mongodb_collection,
                payload=fetch_result,
                endpoint=fetch_result["endpoint"],
                request_params=fetch_result["params"],
                http_status=fetch_result["http_status"],
            )

            if not raw_ingestion_id:
                logger.info("Duplicate payload detected, skipping transformation")
                pipeline_run.status = "success"
                pipeline_run.finished_at = datetime.now(timezone.utc)
                pipeline_run.duration_seconds = (
                    pipeline_run.finished_at - start_time
                ).total_seconds()
                pipeline_run.raw_records = 0
                pipeline_run.processed_records = 0
                await self.db.commit()
                return {
                    "run_id": str(run_id),
                    "status": "skipped",
                    "reason": "duplicate_payload",
                }

            # 3. TRANSFORMAÇÃO
            logger.info("Starting transformation")
            transformer = connector.get_transformer()

            # Valida payload
            if not transformer.validate_payload(fetch_result):
                raise ValueError("Invalid payload structure")

            # Busca IDs necessários
            indicator_ids = await self._get_indicator_ids()
            territory = await self._get_recife_territory()

            if not territory:
                raise ValueError("Recife territory not found in database")

            # Transforma
            measurements_data = transformer.transform(
                raw_payload=fetch_result,
                source_id=source.id,
                indicator_ids=indicator_ids,
                territory_id=territory.id,
                raw_ingestion_id=raw_ingestion_id,
            )

            # 4. CURATED STORAGE
            logger.info(f"Persisting {len(measurements_data)} measurements")
            await self._assign_station_territories(measurements_data, parent_id=territory.id)
            processed_count = await self._upsert_measurements(measurements_data)

            # Atualiza pipeline run
            end_time = datetime.now(timezone.utc)
            pipeline_run.status = "success"
            pipeline_run.finished_at = end_time
            pipeline_run.duration_seconds = (end_time - start_time).total_seconds()
            pipeline_run.raw_records = len(measurements_data)
            pipeline_run.processed_records = processed_count
            pipeline_run.error_records = 0

            await self.db.commit()

            logger.info(
                "APAC pipeline completed successfully",
                extra={
                    "run_id": str(run_id),
                    "processed": processed_count,
                    "duration": pipeline_run.duration_seconds,
                },
            )

            return {
                "run_id": str(run_id),
                "status": "success",
                "processed_records": processed_count,
                "duration_seconds": pipeline_run.duration_seconds,
            }

        except Exception as e:
            logger.error(f"APAC pipeline failed: {e}", exc_info=True)

            # Atualiza pipeline run como erro
            pipeline_run.status = "error"
            pipeline_run.finished_at = datetime.now(timezone.utc)
            pipeline_run.duration_seconds = (
                pipeline_run.finished_at - start_time
            ).total_seconds()
            pipeline_run.error_message = str(e)

            await self.db.commit()

            raise

    async def _get_indicator_ids(self) -> dict:
        """Retorna mapeamento {code -> id} dos indicadores."""
        result = await self.db.execute(select(Indicator))
        indicators = result.scalars().all()
        return {ind.code: ind.id for ind in indicators}

    async def _get_recife_territory(self) -> Optional[Territory]:
        """Retorna território de Recife."""
        result = await self.db.execute(
            select(Territory).where(Territory.code == "2611606")  # Código IBGE Recife
        )
        return result.scalar_one_or_none()

    async def _assign_station_territories(self, measurements: list[dict], parent_id: int) -> None:
        """
        Cada estação APAC vira um território (type='weather_station', code='apac:<código>').
        Sem isso, todas as estações caíam no território Recife com o mesmo horário e
        colidiam na chave única (fonte, indicador, território, horário).
        """
        stations: dict[str, dict] = {}
        for m in measurements:
            meta = m.get("metadata") or {}
            if meta.get("station_code"):
                stations.setdefault(f"apac:{meta['station_code']}", meta)
        if not stations:
            return

        stmt = pg_insert(Territory).values(
            [
                {
                    "code": code,
                    "name": meta.get("station_name") or code,
                    "type": "weather_station",
                    "parent_id": parent_id,
                    "latitude": _to_float(meta.get("latitude")),
                    "longitude": _to_float(meta.get("longitude")),
                    "metadata": {"municipality": meta.get("municipality"), "provider": "APAC"},
                }
                for code, meta in stations.items()
            ]
        ).on_conflict_do_nothing(index_elements=["code"])
        await self.db.execute(stmt)
        result = await self.db.execute(
            select(Territory.code, Territory.id).where(Territory.code.in_(list(stations)))
        )
        ids = dict(result.all())
        for m in measurements:
            code = f"apac:{(m.get('metadata') or {}).get('station_code')}"
            if code in ids:
                m["territory_id"] = ids[code]

    async def _upsert_measurements(self, measurements_data: list[dict], chunk_size: int = 2000) -> int:
        """
        UPSERT em lotes. Em conflito (mesma fonte/indicador/território/data),
        sobrescreve valor e metadados: fontes como InfoDengue revisam semanas
        recentes e previsões são substituídas pela rodada mais nova.
        """
        if not measurements_data:
            return 0

        # Chaves repetidas no mesmo lote quebram o ON CONFLICT DO UPDATE: fica a última
        unique: dict[tuple, dict] = {}
        for m in measurements_data:
            key = (m["source_id"], m["indicator_id"], m.get("territory_id"), m["reference_time"])
            unique[key] = m
        measurements_data = list(unique.values())

        for i in range(0, len(measurements_data), chunk_size):
            chunk = measurements_data[i : i + chunk_size]
            stmt = pg_insert(Measurement).values(chunk)
            stmt = stmt.on_conflict_do_update(
                constraint="uq_measurement_key",
                set_={
                    "value": stmt.excluded.value,
                    "collected_at": stmt.excluded.collected_at,
                    "measurement_type": stmt.excluded.measurement_type,
                    "raw_ingestion_id": stmt.excluded.raw_ingestion_id,
                    "metadata": stmt.excluded.metadata,
                },
            )
            await self.db.execute(stmt)
        await self.db.commit()
        return len(measurements_data)


def _to_float(v) -> Optional[float]:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None
