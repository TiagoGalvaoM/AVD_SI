"""Endpoints para consulta de fontes de dados."""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.db.postgres import get_db
from app.domain.models import DataSource
from app.schemas.measurement import DataSourceResponse, SourceStatusResponse

router = APIRouter()


@router.get("/sources", response_model=list[DataSourceResponse])
async def list_sources(db: AsyncSession = Depends(get_db)):
    """Lista todas as fontes de dados cadastradas."""
    result = await db.execute(select(DataSource))
    sources = result.scalars().all()
    return sources


@router.get("/sources/status", response_model=list[SourceStatusResponse])
async def get_sources_status(db: AsyncSession = Depends(get_db)):
    """Retorna status detalhado de todas as fontes."""
    from sqlalchemy import text

    sql = """
    SELECT
        ds.id as source_id,
        ds.name as source_name,
        ds.provider,
        ds.source_type,
        ds.update_frequency,
        ds.active,
        (
            SELECT pr.started_at
            FROM pipeline_runs pr
            WHERE pr.source_id = ds.id
            ORDER BY pr.started_at DESC
            LIMIT 1
        ) as last_run,
        (
            SELECT pr.finished_at
            FROM pipeline_runs pr
            WHERE pr.source_id = ds.id
            ORDER BY pr.started_at DESC
            LIMIT 1
        ) as last_finished,
        (
            SELECT pr.status
            FROM pipeline_runs pr
            WHERE pr.source_id = ds.id
            ORDER BY pr.started_at DESC
            LIMIT 1
        ) as last_status,
        (
            SELECT pr.error_message
            FROM pipeline_runs pr
            WHERE pr.source_id = ds.id
              AND pr.status = 'error'
            ORDER BY pr.started_at DESC
            LIMIT 1
        ) as last_error,
        (
            SELECT pr.processed_records
            FROM pipeline_runs pr
            WHERE pr.source_id = ds.id
            ORDER BY pr.started_at DESC
            LIMIT 1
        ) as last_processed_records,
        (
            SELECT COUNT(*)
            FROM pipeline_runs pr
            WHERE pr.source_id = ds.id
              AND pr.status = 'success'
        ) as success_runs,
        (
            SELECT COUNT(*)
            FROM pipeline_runs pr
            WHERE pr.source_id = ds.id
              AND pr.status = 'error'
        ) as error_runs,
        COUNT(DISTINCT m.id) as total_measurements,
        (
            SELECT MAX(pr.finished_at)
            FROM pipeline_runs pr
            WHERE pr.source_id = ds.id
              AND pr.status = 'success'
        ) as last_success,
        (
            SELECT MAX(m2.reference_time)
            FROM measurements m2
            WHERE m2.source_id = ds.id
        ) as latest_measurement_time
    FROM data_sources ds
    LEFT JOIN measurements m ON ds.id = m.source_id
    GROUP BY ds.id, ds.name, ds.provider, ds.source_type, ds.update_frequency, ds.active
    ORDER BY last_run DESC NULLS LAST
    """

    result = await db.execute(text(sql))
    rows = result.fetchall()

    return [
        {
            "source_id": row[0],
            "source_name": row[1],
            "provider": row[2],
            "source_type": row[3],
            "update_frequency": row[4],
            "active": row[5],
            "last_run": row[6],
            "last_finished": row[7],
            "last_status": row[8],
            "last_error": row[9],
            "last_processed_records": row[10] or 0,
            "success_runs": row[11],
            "error_runs": row[12],
            "total_measurements": row[13],
            "last_success": row[14],
            "latest_measurement_time": row[15],
        }
        for row in rows
    ]
