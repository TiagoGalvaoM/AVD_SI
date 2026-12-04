"""
Carga da leptospirose (SINAN/DATASUS) para Recife, por semana epidemiológica.

Baixa LEPTBRaa.dbc de START_YEAR até o ano atual (finais + preliminares),
filtra residentes de Recife e grava 4 séries semanais na fonte `sinan_datasus`.
Os arquivos ficam em backend/.cache/sinan (os finais não são baixados de novo).

Idempotente. Uso:  cd backend && poetry run python scripts/load_sinan_leptospirose.py [ano_inicial]
"""
import asyncio
import os
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import text

from app.core.logging import setup_logging
from app.db.postgres import AsyncSessionLocal
from app.ingestion.sinan_leptospirose import INDICATOR_CATALOG, aggregate_weekly, download, recife_records
from app.services.pipeline_service import PipelineService

setup_logging()

START_YEAR = int(sys.argv[1]) if len(sys.argv) > 1 else 2015
CACHE = Path(__file__).resolve().parents[1] / ".cache" / "sinan"


async def main() -> None:
    today = date.today()
    records, prelim_years = [], set()
    for year in range(START_YEAR, today.year + 1):
        path, prelim = download(year, CACHE)
        recs = recife_records(path.read_bytes())
        records.extend(recs)
        if prelim:
            prelim_years.add(year)
        print(f"  {year}: {len(recs):4d} notificações de residentes{' (preliminar)' if prelim else ''}")

    weekly = aggregate_weekly(records, date(START_YEAR, 1, 4), today)
    # remove a cauda de semanas vazias depois do último dado disponível
    last = weekly.index[weekly["notificados"] > 0].max()
    weekly = weekly[weekly.index <= last]

    async with AsyncSessionLocal() as db:
        await db.execute(
            text(
                """
                INSERT INTO data_sources (name, provider, source_type, url, update_frequency, active)
                VALUES ('sinan_datasus', 'SINAN / DATASUS (Ministério da Saúde)', 'ftp',
                        'ftp://ftp.datasus.gov.br/dissemin/publicos/SINAN/DADOS', 'monthly', true)
                ON CONFLICT (name) DO UPDATE SET active = true
                """
            )
        )
        for code, name, category, unit in INDICATOR_CATALOG:
            await db.execute(
                text(
                    "INSERT INTO indicators (code, name, category, unit) VALUES (:c, :n, :cat, :u) "
                    "ON CONFLICT (code) DO UPDATE SET name = EXCLUDED.name"
                ),
                dict(c=code, n=name, cat=category, u=unit),
            )
        await db.commit()
        source_id = (await db.execute(text("SELECT id FROM data_sources WHERE name = 'sinan_datasus'"))).scalar()
        territory_id = (await db.execute(text("SELECT id FROM territories WHERE code = '2611606'"))).scalar()
        if territory_id is None:  # sem território, o UPSERT não reconhece a chave e duplica linhas
            raise SystemExit("Território de Recife (código IBGE 2611606) não encontrado.")
        ind = dict(
            (await db.execute(text("SELECT code, id FROM indicators WHERE code LIKE 'lepto_%'"))).fetchall()
        )

        now = datetime.now(timezone.utc)
        rows = []
        for week, r in weekly.iterrows():
            ref = datetime(week.year, week.month, week.day, tzinfo=timezone.utc)
            for series in ("notificados", "confirmados", "enchente", "obitos"):
                code = f"lepto_{series}"
                rows.append(
                    {
                        "source_id": source_id,
                        "indicator_id": ind[code],
                        "territory_id": territory_id,
                        "reference_time": ref,
                        "collected_at": now,
                        "value": float(r[series]),
                        "unit": "casos",
                        "measurement_type": "observed",
                        "raw_ingestion_id": None,
                        "metadata": {
                            "aggregation": "epiweek_symptom_onset",
                            "residence": "261160",
                            "preliminary": week.year in prelim_years,
                        },
                    }
                )
        n = await PipelineService(db, None)._upsert_measurements(rows)
        await db.execute(
            text(
                "INSERT INTO pipeline_runs (id, source_id, status, started_at, finished_at, processed_records) "
                "VALUES (gen_random_uuid(), :s, 'success', :t, now(), :n)"
            ),
            dict(s=source_id, t=now, n=n),
        )
        await db.commit()

    tot = weekly.sum()
    print(
        f"✔ {len(weekly)} semanas ({weekly.index.min().date()} → {weekly.index.max().date()}) · "
        f"{tot.notificados} notificações, {tot.confirmados} confirmados, "
        f"{tot.enchente} com contato com enchente, {tot.obitos} óbitos"
    )


if __name__ == "__main__":
    asyncio.run(main())
