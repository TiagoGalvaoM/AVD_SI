"""
Microdados de dengue, chikungunya e zika do Portal de Dados Abertos do Recife
(pacote `casos-de-dengue-zika-e-chikungunya`), por distrito sanitário de residência.

Os arquivos anuais (2015 → ano anterior) mudam de formato ao longo do tempo:
- separador vírgula ou ponto e vírgula, com ou sem aspas;
- dois dicionários de colunas: nomes SINAN (`dt_sin_pri`, `id_distrit`, `classi_fin`)
  ou nomes descritivos (`dt_diagnostico_sintoma`, `co_distrito_residencia`,
  `tp_classificacao_final`);
- números gravados como texto decimal ("117.0").
Este módulo normaliza tudo para registros {doença, semana, distrito, classificação}.

Classificação final (dicionário SINAN Online, 2014 em diante):
- dengue: 10 dengue, 11 com sinais de alarme, 12 grave → confirmado; 5 → descartado
- chikungunya: 13 → confirmado; 5 → descartado
- zika (SINAN Net): 1 → confirmado; 2 → descartado
"""
from __future__ import annotations

import csv
import io
import json
import re
import urllib.request
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

PACKAGE_URL = "https://dados.recife.pe.gov.br/api/3/action/package_show?id=casos-de-dengue-zika-e-chikungunya"
RECIFE_IBGE6 = "261160"

# Código SINAN do distrito sanitário de residência → (número do DS, rótulo)
DISTRICTS: dict[str, tuple[int, str]] = {
    "117": (1, "DS I · Centro"),
    "118": (2, "DS II · Norte"),
    "119": (3, "DS III · Noroeste"),
    "120": (4, "DS IV · Oeste"),
    "121": (5, "DS V · Sudoeste"),
    "122": (6, "DS VI · Sul"),
    "546": (7, "DS VII · Noroeste (morros)"),
    "547": (8, "DS VIII · Sul (Ibura/Jordão)"),
}

CONFIRMED = {"dengue": {10, 11, 12}, "chikungunya": {13}, "zika": {1}}
DISCARDED = {"dengue": {5}, "chikungunya": {5}, "zika": {2}}

ALIASES = {
    "date": ("dt_sin_pri", "dt_diagnostico_sintoma"),
    "week": ("sem_pri", "ds_semana_sintoma"),
    "mun": ("id_mn_resi", "co_municipio_residencia"),
    "district": ("id_distrit", "co_distrito_residencia"),
    "classi": ("classi_fin", "tp_classificacao_final"),
    "agravo": ("id_agravo", "co_cid"),
}
# CID do agravo (sem ponto): o portal já publicou arquivo de uma doença no lugar de outra
AGRAVO = {"dengue": ("A90",), "chikungunya": ("A920", "A92"), "zika": ("A928", "U069")}


@dataclass(frozen=True)
class Resource:
    disease: str
    year: int
    name: str
    url: str


def classify_resource(name: str) -> tuple[str, int] | None:
    low = name.lower()
    disease = "dengue" if "dengue" in low else "chikungunya" if "chikungunya" in low else "zika" if "zika" in low else None
    m = re.search(r"(20\d\d)", name)
    if not disease or not m or "metadado" in low or "tabela" in low:
        return None
    return disease, int(m.group(1))


def list_resources(timeout: int = 60) -> list[Resource]:
    with urllib.request.urlopen(PACKAGE_URL, timeout=timeout) as r:
        pkg = json.load(r)["result"]
    out = []
    for res in pkg["resources"]:
        if (res.get("format") or "").upper() != "CSV":
            continue
        c = classify_resource(res.get("name", ""))
        if c:
            out.append(Resource(c[0], c[1], res["name"].strip(), res["url"]))
    return out


def download(res: Resource, cache_dir: Path, force: bool = False, timeout: int = 300) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / f"{res.disease}_{res.year}.csv"
    if path.exists() and not force:
        return path
    with urllib.request.urlopen(res.url, timeout=timeout) as r:
        path.write_bytes(r.read())
    return path


# --------------------------------------------------------------------------- #
# Leitura e normalização
# --------------------------------------------------------------------------- #
def read_csv_any(raw: bytes) -> list[dict[str, str]]:
    """CSV com separador ',' ou ';' (detectado no cabeçalho), UTF-8 ou Latin-1; chaves em minúsculas."""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    header = text.split("\n", 1)[0]
    delim = ";" if header.count(";") > header.count(",") else ","
    reader = csv.reader(io.StringIO(text), delimiter=delim)
    cols = [c.strip().strip('"').lower() for c in next(reader)]
    return [dict(zip(cols, row)) for row in reader if row]


def _get(rec: dict[str, str], key: str) -> str:
    for alias in ALIASES[key]:
        v = rec.get(alias)
        if v not in (None, ""):
            return v.strip().strip('"')
    return ""


def _code(v: str) -> str:
    """'117.0' → '117'; vazio/inválido → ''."""
    try:
        return str(int(float(v)))
    except (TypeError, ValueError):
        return ""


def parse_day(v: str) -> date | None:
    v = (v or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%y", "%Y%m%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(v[:19] if "%H" in fmt else v[:10], fmt).date()
        except ValueError:
            continue
    return None


def epiweek_sunday(d: date) -> date:
    """Domingo que inicia a semana epidemiológica do dia d."""
    return d - timedelta(days=(d.weekday() + 1) % 7)


def week_from_code(v: str) -> date | None:
    """Semana epidemiológica 'AAAASS' → domingo inicial (regra: SE 1 contém o 4 de janeiro)."""
    c = _code(v)
    if len(c) != 6:
        return None
    year, wk = int(c[:4]), int(c[4:])
    if not 1 <= wk <= 53:
        return None
    first = epiweek_sunday(date(year, 1, 4))
    return first + timedelta(weeks=wk - 1)


def normalize(
    records: list[dict[str, str]], disease: str, file_year: int | None = None
) -> tuple[list[dict], Counter]:
    """
    Registros de residentes de Recife → {week, district, status}. Devolve também o motivo dos
    descartes. Com file_year, só aceita início de sintomas entre 1º/jan do ano anterior e o fim
    do ano do arquivo (descarta erros de digitação como 1950).
    """
    out, dropped = [], Counter()
    lo = date(file_year - 1, 1, 1) if file_year else None
    hi = date(file_year, 12, 31) if file_year else None
    conf, disc = CONFIRMED[disease], DISCARDED[disease]
    for rec in records:
        ag = _get(rec, "agravo").replace(".", "").upper()
        # chikungunya antigo vem só como "A92"; aceita-o, mas nunca A928 (zika) como chikungunya
        if ag and (ag not in AGRAVO[disease] and not ag.startswith(tuple(a for a in AGRAVO[disease] if len(a) > 3))):
            dropped[f"agravo de outra doença ({ag})"] += 1
            continue
        mun = _code(_get(rec, "mun"))
        if mun and mun != RECIFE_IBGE6:
            dropped["fora de Recife"] += 1
            continue
        day = parse_day(_get(rec, "date"))
        week = epiweek_sunday(day) if day else week_from_code(_get(rec, "week"))
        if week is None:
            dropped["sem data de sintomas"] += 1
            continue
        if lo and not (lo <= week <= hi):
            dropped["data de sintomas fora do período"] += 1
            continue
        cl = _code(_get(rec, "classi"))
        status = "confirmado" if cl and int(cl) in conf else "descartado" if cl and int(cl) in disc else "outro"
        district = _code(_get(rec, "district"))
        if district not in DISTRICTS:
            dropped["sem distrito"] += 1
            district = ""
        out.append({"disease": disease, "week": week, "district": district, "status": status})
    return out, dropped


def aggregate_weekly(rows: list[dict], start: date, end: date) -> pd.DataFrame:
    """
    Contagens semanais por doença × distrito ('' = sem distrito; 'all' = cidade):
    colunas notified, confirmed, discarded. Semanas sem registro entram com zero.
    """
    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=["disease", "district", "week", "notified", "confirmed", "discarded"])
    df["week"] = pd.to_datetime(df["week"])
    df = df[(df["week"] >= pd.Timestamp(start)) & (df["week"] <= pd.Timestamp(end))]
    df["notified"] = 1
    df["confirmed"] = (df["status"] == "confirmado").astype(int)
    df["discarded"] = (df["status"] == "descartado").astype(int)
    city = df.assign(district="all")
    g = pd.concat([df, city]).groupby(["disease", "district", "week"])[["notified", "confirmed", "discarded"]].sum()
    weeks = pd.date_range(epiweek_sunday(start), end, freq="7D")
    full = []
    for (dis, dist), sub in g.groupby(level=[0, 1]):
        s = sub.droplevel([0, 1]).reindex(weeks, fill_value=0)
        s.index.name = "week"
        full.append(s.reset_index().assign(disease=dis, district=dist))
    return pd.concat(full, ignore_index=True)[["disease", "district", "week", "notified", "confirmed", "discarded"]]
