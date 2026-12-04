"""
Carga dos microdados de dengue, chikungunya e zika do Portal de Dados Abertos do Recife,
agregados por semana epidemiológica (início dos sintomas) e distrito sanitário de residência.

Grava na fonte `recife_arbo_ds`, com um território por distrito sanitário (tipo
`health_district`) e o total da cidade no território de Recife. Indicadores:
{dengue,chik,zika}_casos_{notificados,confirmados,descartados}.

Arquivos em backend/.cache/recife_arbo (anos fechados não são baixados de novo; use
--force para rebaixar). Arquivos idênticos publicados sob outra doença são ignorados
(o portal publica "Zika 2021" com o conteúdo de chikungunya 2021).

Idempotente. Uso:  cd backend && poetry run python scripts/load_recife_arbo_districts.py [ano_inicial] [--force]
"""
import asyncio
import hashlib
import os
import sys
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pandas as pd  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.logging import setup_logging  # noqa: E402
from app.db.postgres import AsyncSessionLocal  # noqa: E402
from app.ingestion import recife_arbo_microdata as rm  # noqa: E402
from app.services.pipeline_service import PipelineService  # noqa: E402

setup_logging()

ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
START_YEAR = int(ARGS[0]) if ARGS else 2015
FORCE = "--force" in sys.argv
CACHE = Path(__file__).resolve().parents[1] / ".cache" / "recife_arbo"
PREFIX = {"dengue": "dengue", "chikungunya": "chik", "zika": "zika"}
SERIES = {"notified": "notificados", "confirmed": "confirmados", "discarded": "descartados"}


async def main() -> None:
    resources = sorted(
        (r for r in rm.list_resources() if r.year >= START_YEAR), key=lambda r: (r.year, r.disease)
    )
    seen: dict[str, str] = {}
    rows, report = [], []
    for res in resources:
        path = rm.download(res, CACHE, force=FORCE or res.year >= date.today().year - 1)
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest in seen:
            print(f"  ⚠ {res.disease} {res.year}: conteúdo idêntico a {seen[digest]} — ignorado")
            continue
        seen[digest] = f"{res.disease} {res.year}"
        recs = rm.read_csv_any(raw)
        norm, dropped = rm.normalize(recs, res.disease, res.year)
        rows.extend(norm)
        st = Counter(r["status"] for r in norm)
        report.append((res.disease, res.year, len(recs), len(norm), st, dropped))
        print(
            f"  {res.disease:11s} {res.year}: {len(norm):6d} notificações "
            f"({st['confirmado']} confirmadas, {st['descartado']} descartadas)"
            + (f" · fora: {dict(dropped)}" if dropped else "")
        )

    last_year = max(r.year for r in resources)
    weekly = rm.aggregate_weekly(rows, date(START_YEAR, 1, 1), date(last_year, 12, 31))
    # cada doença vai só até a última semana com notificação na cidade
    keep = []
    for dis, sub in weekly.groupby("disease"):
        city = sub[sub["district"] == "all"]
        nz = city.loc[city["notified"] > 0, "week"]
        keep.append(sub[(sub["week"] >= nz.min()) & (sub["week"] <= nz.max())])
    weekly = pd.concat(keep)

    async with AsyncSessionLocal() as db:
        await db.execute(
            text(
                """
                INSERT INTO data_sources (name, provider, source_type, url, update_frequency, active)
                VALUES ('recife_arbo_ds', 'Prefeitura do Recife — Dados Abertos (microdados SINAN por distrito)',
                        'api', 'https://dados.recife.pe.gov.br/dataset/casos-de-dengue-zika-e-chikungunya',
                        'yearly', true)
                ON CONFLICT (name) DO UPDATE SET active = true
                """
            )
        )
        city_id = (await db.execute(text("SELECT id FROM territories WHERE code = '2611606'"))).scalar()
        if city_id is None:  # sem território, o UPSERT não reconhece a chave e duplica linhas
            raise SystemExit("Território de Recife (código IBGE 2611606) não encontrado.")
        for code, (num, label) in rm.DISTRICTS.items():
            await db.execute(
                text(
                    """
                    INSERT INTO territories (code, name, type, parent_id, metadata)
                    VALUES (:code, :name, 'health_district', :parent,
                            jsonb_build_object('sinan_code', CAST(:sinan AS text), 'ds_number', CAST(:num AS int)))
                    ON CONFLICT (code) DO UPDATE SET name = EXCLUDED.name, metadata = EXCLUDED.metadata
                    """
                ),
                dict(code=f"recife_ds_{code}", name=label, parent=city_id, sinan=code, num=num),
            )
        for dis, pre in PREFIX.items():
            for series in SERIES.values():
                await db.execute(
                    text(
                        "INSERT INTO indicators (code, name, category, unit, description) "
                        "VALUES (:c, :n, 'epidemiology', 'cases', :d) ON CONFLICT (code) DO NOTHING"
                    ),
                    dict(
                        c=f"{pre}_casos_{series}",
                        n=f"{dis.capitalize()} - Casos {series.capitalize()}",
                        d=f"Casos {series} de {dis} (Dados Abertos Recife)",
                    ),
                )
        await db.commit()
        source_id = (await db.execute(text("SELECT id FROM data_sources WHERE name = 'recife_arbo_ds'"))).scalar()
        terr = dict(
            (await db.execute(text("SELECT code, id FROM territories WHERE code LIKE 'recife_ds_%'"))).fetchall()
        )
        terr["all"] = city_id
        ind = dict((await db.execute(text("SELECT code, id FROM indicators"))).fetchall())

        now = datetime.now(timezone.utc)
        out = []
        for r in weekly.itertuples(index=False):
            if r.district == "":
                continue  # sem distrito: entra só no total da cidade
            tid = terr["all"] if r.district == "all" else terr[f"recife_ds_{r.district}"]
            ref = datetime(r.week.year, r.week.month, r.week.day, tzinfo=timezone.utc)
            for col, series in SERIES.items():
                out.append(
                    {
                        "source_id": source_id,
                        "indicator_id": ind[f"{PREFIX[r.disease]}_casos_{series}"],
                        "territory_id": tid,
                        "reference_time": ref,
                        "collected_at": now,
                        "value": float(getattr(r, col)),
                        "unit": "casos",
                        "measurement_type": "observed",
                        "raw_ingestion_id": None,
                        "metadata": {
                            "aggregation": "epiweek_symptom_onset",
                            "district_sinan": None if r.district == "all" else r.district,
                        },
                    }
                )
        n = await PipelineService(db, None)._upsert_measurements(out)
        await db.execute(
            text(
                "INSERT INTO pipeline_runs (id, source_id, status, started_at, finished_at, processed_records) "
                "VALUES (gen_random_uuid(), :s, 'success', :t, now(), :n)"
            ),
            dict(s=source_id, t=now, n=n),
        )
        await db.commit()

    print(f"✔ {n} medições gravadas ({weekly['week'].min().date()} → {weekly['week'].max().date()})")
    city = weekly[weekly["district"] == "all"].groupby("disease")[["notified", "confirmed"]].sum()
    print(city.to_string())


if __name__ == "__main__":
    asyncio.run(main())
