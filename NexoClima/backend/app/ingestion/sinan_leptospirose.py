"""
Leptospirose em Recife a partir dos microdados do SINAN (DATASUS).

Arquivos nacionais por ano de notificação:
  ftp://ftp.datasus.gov.br/dissemin/publicos/SINAN/DADOS/FINAIS/LEPTBRaa.dbc
  ftp://ftp.datasus.gov.br/dissemin/publicos/SINAN/DADOS/PRELIM/LEPTBRaa.dbc  (anos em aberto)

Filtra residentes em Recife (ID_MN_RESI = 261160) e agrega por semana
epidemiológica de início dos sintomas (DT_SIN_PRI; na falta, DT_NOTIFIC):
  - notificados: todas as notificações (suspeitos)
  - confirmados: CLASSI_FIN = 1
  - enchente:    notificados que relataram contato com água/lama de enchente
                 nos 30 dias anteriores (ANT_CB_LAM = 1)
  - obitos:      EVOLUCAO = 2 (óbito pelo agravo)
"""
from __future__ import annotations

import urllib.request
from datetime import date, timedelta
from pathlib import Path
from typing import Iterable

import pandas as pd

from app.ingestion.datasus_dbc import dbc_to_dbf, parse_date, read_dbf

RECIFE_IBGE6 = "261160"
FTP_BASE = "ftp://ftp.datasus.gov.br/dissemin/publicos/SINAN/DADOS"
COLUMNS = {"ID_MN_RESI", "DT_SIN_PRI", "DT_NOTIFIC", "CLASSI_FIN", "ANT_CB_LAM", "EVOLUCAO"}
SERIES = ("notificados", "confirmados", "enchente", "obitos")

INDICATOR_CATALOG = [
    ("lepto_notificados", "Leptospirose: notificações (residentes, por SE de início dos sintomas)", "health", "casos"),
    ("lepto_confirmados", "Leptospirose: casos confirmados (CLASSI_FIN = 1)", "health", "casos"),
    ("lepto_enchente", "Leptospirose: notificações com contato com água/lama de enchente", "health", "casos"),
    ("lepto_obitos", "Leptospirose: óbitos pelo agravo", "health", "obitos"),
]


def epiweek_sunday(d: date) -> date:
    """Domingo que inicia a semana epidemiológica da data."""
    return d - timedelta(days=(d.weekday() + 1) % 7)


def download(year: int, cache_dir: Path) -> tuple[Path, bool]:
    """Baixa LEPTBRaa.dbc (FINAIS, senão PRELIM). Retorna (arquivo, preliminar)."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    name = f"LEPTBR{year % 100:02d}.dbc"
    for folder, prelim in (("FINAIS", False), ("PRELIM", True)):
        target = cache_dir / f"{folder}_{name}"
        if target.exists() and not prelim:  # finais não mudam; preliminares sim
            return target, prelim
        try:
            with urllib.request.urlopen(f"{FTP_BASE}/{folder}/{name}", timeout=180) as r:
                target.write_bytes(r.read())
            return target, prelim
        except Exception:
            continue
    raise FileNotFoundError(f"{name} não encontrado no FTP do DATASUS")


def recife_records(raw_dbc: bytes) -> list[dict]:
    dbf = dbc_to_dbf(raw_dbc)
    return [r for r in read_dbf(dbf, COLUMNS) if r.get("ID_MN_RESI") == RECIFE_IBGE6]


def aggregate_weekly(records: Iterable[dict], start: date, end: date) -> pd.DataFrame:
    """Contagens semanais, com zeros explícitos entre `start` e `end`."""
    rows = []
    for r in records:
        d = parse_date(r.get("DT_SIN_PRI", "")) or parse_date(r.get("DT_NOTIFIC", ""))
        if d is None:
            continue
        rows.append(
            {
                "week": epiweek_sunday(d),
                "notificados": 1,
                "confirmados": int(r.get("CLASSI_FIN") == "1"),
                "enchente": int(r.get("ANT_CB_LAM") == "1"),
                "obitos": int(r.get("EVOLUCAO") == "2"),
            }
        )
    weeks = pd.date_range(epiweek_sunday(start), epiweek_sunday(end), freq="7D")
    if not rows:
        return pd.DataFrame(0, index=weeks, columns=list(SERIES))
    df = pd.DataFrame(rows)
    df["week"] = pd.to_datetime(df["week"])
    out = df.groupby("week")[list(SERIES)].sum()
    return out.reindex(weeks, fill_value=0).astype(int)
