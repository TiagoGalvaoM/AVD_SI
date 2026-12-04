"""
Scheduler para execução automática dos pipelines.
"""
import asyncio
import zlib
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import text
from app.core.config import settings
from app.core.logging import get_logger
from app.db.postgres import AsyncSessionLocal, engine
from app.db.mongodb import mongodb
from app.services.pipeline_service import PipelineService

logger = get_logger(__name__)

# Rodando num computador pessoal: se a máquina dormir no horário de um job, ele roda
# uma vez ao acordar (coalesce), desde que o atraso seja menor que 12 h.
scheduler = AsyncIOScheduler(
    timezone="America/Recife",
    job_defaults={"coalesce": True, "misfire_grace_time": 12 * 3600, "max_instances": 1},
)


@asynccontextmanager
async def single_instance(job: str):
    """
    Trava no Postgres (advisory lock de transação) para que, se houver mais de um servidor
    rodando o agendador (ex.: um processo antigo esquecido), só um execute cada job.
    Rende True para quem obteve a trava.
    """
    key = zlib.crc32(f"nexoclima:{job}".encode())
    async with engine.connect() as conn:
        async with conn.begin():
            got = (await conn.execute(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": key})).scalar()
            yield bool(got)


async def _recently_ran(source: str, minutes: int = 10) -> bool:
    """Outra instância já coletou esta fonte há poucos minutos (agendas defasadas)."""
    async with AsyncSessionLocal() as db:
        n = (
            await db.execute(
                text(
                    "SELECT count(*) FROM pipeline_runs pr JOIN data_sources s ON s.id = pr.source_id "
                    "WHERE s.name = :s AND pr.started_at > now() - make_interval(mins => :m) "
                    "AND pr.status IN ('success', 'running')"
                ),
                {"s": source, "m": minutes},
            )
        ).scalar()
    return bool(n)


async def _run(name: str, method: str, source: str | None = None, **kwargs):
    try:
        async with single_instance(method) as mine:
            if not mine:
                logger.info(f"Scheduler: {name} já está rodando em outra instância; ignorado")
                return
            if source and await _recently_ran(source):
                logger.info(f"Scheduler: {name} coletado há menos de 10 min; ignorado")
                return
            await _run_unlocked(name, method, **kwargs)
    except Exception as e:
        logger.error(f"Scheduler: {name} failed - {e}", exc_info=True)


async def _run_unlocked(name: str, method: str, **kwargs):
    logger.info(f"Scheduler: starting {name}")
    for attempt in (1, 2):
        try:
            async with AsyncSessionLocal() as db:
                service = PipelineService(
                    db_session=db, mongodb_collection=mongodb.get_collection("raw_ingestions")
                )
                result = await getattr(service, method)(**kwargs)
                logger.info(f"Scheduler: {name} completed - {result}")
                return
        except Exception as e:
            # o Neon às vezes fecha a conexão no meio da operação: tenta mais uma vez
            transient = "connection" in str(e).lower() and "closed" in str(e).lower()
            if attempt == 1 and transient:
                logger.warning(f"Scheduler: {name} perdeu a conexão com o banco; nova tentativa em 10 s")
                await asyncio.sleep(10)
                continue
            logger.error(f"Scheduler: {name} failed - {e}", exc_info=True)
            return


async def run_weather_pipeline_job():
    await _run("weather (Open-Meteo forecast)", "run_weather_pipeline", source="open_meteo")


async def run_apac_pipeline_job():
    await _run("APAC (chuva observada)", "run_apac_pipeline", source="apac")


async def run_infodengue_pipeline_job():
    # Últimas 12 SEs: o nowcasting do InfoDengue revisa as semanas recentes
    await _run("InfoDengue", "run_infodengue_pipeline", source="infodengue", weeks_back=12)


async def run_climate_archive_pipeline_job():
    # Reprocessa 30 dias: a reanálise ERA5T consolida dias recentes com atraso
    start = datetime.utcnow().date() - timedelta(days=30)
    await _run("Open-Meteo Archive (ERA5)", "run_climate_archive_pipeline", source="open_meteo_archive", start=start)


async def record_forecasts_job():
    """Grava a projeção do dia (registro de previsões), depois das coletas da manhã."""
    from app.analytics.forecast_log import record_all

    try:
        async with single_instance("forecast_log") as mine:
            if not mine:
                return
            async with AsyncSessionLocal() as db:
                logger.info(f"Scheduler: registro de previsões - {await record_all(db)}")
    except Exception as e:
        logger.error(f"Scheduler: registro de previsões falhou - {e}", exc_info=True)


# fonte -> (job, idade máxima aceitável da última coleta bem-sucedida)
CATCH_UP = {
    "open_meteo": (run_weather_pipeline_job, timedelta(hours=2)),
    "apac": (run_apac_pipeline_job, timedelta(hours=2)),
    "infodengue": (run_infodengue_pipeline_job, timedelta(hours=26)),
    "open_meteo_archive": (run_climate_archive_pipeline_job, timedelta(hours=26)),
}


async def catch_up_job():
    """
    Ao iniciar: marca como interrompidas as execuções que ficaram 'running' (servidor
    reiniciado ou máquina suspensa no meio da coleta) e roda já as fontes atrasadas.
    """
    try:
        async with AsyncSessionLocal() as db:
            fixed = await db.execute(
                text(
                    "UPDATE pipeline_runs SET status = 'error', finished_at = now(), "
                    "error_message = 'interrompida (servidor reiniciado ou máquina suspensa)' "
                    "WHERE status = 'running' AND started_at < now() - interval '30 minutes'"
                )
            )
            rows = await db.execute(
                text(
                    "SELECT s.name, MAX(pr.finished_at) FROM data_sources s "
                    "LEFT JOIN pipeline_runs pr ON pr.source_id = s.id AND pr.status = 'success' "
                    "WHERE s.name = ANY(:names) GROUP BY s.name"
                ),
                {"names": list(CATCH_UP)},
            )
            last = dict(rows.fetchall())
            await db.commit()
        if fixed.rowcount:
            logger.info(f"Scheduler: {fixed.rowcount} execuções interrompidas marcadas como erro")
    except Exception as e:
        logger.error(f"Scheduler: catch-up falhou ao consultar o banco - {e}")
        return
    now = datetime.now(tz=scheduler.timezone)
    for source, (job, max_age) in CATCH_UP.items():
        t = last.get(source)
        if t is None or now - t > max_age:
            logger.info(f"Scheduler: {source} atrasada (última coleta: {t}); executando agora")
            await job()
    # grava a projeção de hoje se ainda não foi gravada (o registro ignora duplicatas)
    await record_forecasts_job()


def start_scheduler():
    """Inicia o scheduler com jobs configurados."""
    jobs = [
        (run_weather_pipeline_job, IntervalTrigger(minutes=settings.collection_interval_minutes), "weather_pipeline"),
        (run_apac_pipeline_job, IntervalTrigger(minutes=60), "apac_pipeline"),
        (run_infodengue_pipeline_job, CronTrigger(hour=6, minute=15), "infodengue_pipeline"),
        (run_climate_archive_pipeline_job, CronTrigger(hour=6, minute=30), "climate_archive_pipeline"),
        (record_forecasts_job, CronTrigger(hour=7, minute=0), "forecast_log"),
    ]
    for func, trigger, job_id in jobs:
        scheduler.add_job(func, trigger=trigger, id=job_id, name=job_id, replace_existing=True)

    scheduler.add_job(
        catch_up_job,
        trigger=DateTrigger(run_date=datetime.now() + timedelta(seconds=20)),
        id="catch_up",
        name="catch_up",
        replace_existing=True,
    )
    scheduler.start()
    logger.info(
        "Scheduler started: Open-Meteo e APAC a cada hora; InfoDengue e ERA5 às 06h15/06h30; registro de previsões às 07h"
    )


def stop_scheduler():
    """Para o scheduler."""
    if scheduler.running:
        scheduler.shutdown()
        logger.info("Scheduler stopped")
