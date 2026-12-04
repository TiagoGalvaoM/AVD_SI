"""
Endpoints para dados geográficos (distritos, bairros, mapas).
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from typing import Optional
from app.db.postgres import get_db
from datetime import datetime

router = APIRouter()


@router.get("/districts/recife")
async def get_recife_districts_data(
    disease: str = Query("dengue", description="Doença: dengue, chikungunya, zika"),
    metric: str = Query("casos_notificados", description="Métrica: casos_notificados, casos_confirmados"),
    limit_weeks: int = Query(4, description="Últimas N semanas epidemiológicas"),
    db: AsyncSession = Depends(get_db),
):
    """
    Retorna dados de arboviroses agregados por distrito sanitário de Recife.

    Recife tem 8 Distritos Sanitários (DS I a VIII):
    - DS I: Região Norte (códigos 117, 119)
    - DS II: Região Nordeste (código 118)
    - DS III: Região Noroeste (código 120)
    - DS IV: Região Oeste (código 121)
    - DS V: Região Sudoeste (código 122)
    - DS VI: Região Sul (códigos 546, 547)
    - etc.

    Returns:
        Lista de distritos com total de casos e bairros afetados
    """
    # Construir código do indicador
    disease_prefix = "dengue" if disease == "dengue" else disease[:4]
    indicator_code = f"{disease_prefix}_{metric}"

    # Soma a contagem real de cada distrito (metadata.by_district) nas últimas N semanas
    query = text("""
        WITH latest_weeks AS (
            SELECT DISTINCT m.metadata->>'epiweek' AS epiweek
            FROM measurements m
            JOIN indicators i ON m.indicator_id = i.id
            WHERE i.code = :indicator_code AND m.metadata ? 'by_district'
            ORDER BY epiweek DESC
            LIMIT :limit_weeks
        )
        SELECT
            d.key AS district_code,
            SUM(d.value::numeric) AS total_cases,
            array_agg(DISTINCT m.metadata->>'epiweek' ORDER BY m.metadata->>'epiweek' DESC) AS epiweeks
        FROM measurements m
        JOIN indicators i ON m.indicator_id = i.id
        CROSS JOIN LATERAL jsonb_each_text(m.metadata->'by_district') AS d(key, value)
        WHERE i.code = :indicator_code
          AND m.metadata->>'epiweek' IN (SELECT epiweek FROM latest_weeks)
        GROUP BY d.key
        ORDER BY total_cases DESC
    """)

    result = await db.execute(query, {"indicator_code": indicator_code, "limit_weeks": limit_weeks})
    rows = result.all()
    n_weeks = max((len(r.epiweeks) for r in rows), default=0)

    districts = [
        {
            "district_code": row.district_code,
            "district_name": get_district_name(row.district_code),
            "ds_number": DISTRICTS.get(row.district_code, (None, None))[0],
            "total_cases": int(row.total_cases),
            "weeks_count": n_weeks,
            "epiweeks": row.epiweeks,
            "avg_cases_per_week": round(float(row.total_cases) / n_weeks, 1) if n_weeks else 0,
        }
        for row in rows
        if row.district_code in DISTRICTS
    ]
    epiweeks = sorted({w for r in rows for w in r.epiweeks})

    return {
        "disease": disease,
        "metric": metric,
        "period": f"Últimas {limit_weeks} semanas epidemiológicas",
        "epiweek_range": [epiweeks[0], epiweeks[-1]] if epiweeks else None,
        "total_districts": len(districts),
        "districts": districts,
        "generated_at": datetime.utcnow().isoformat()
    }


@router.get("/neighborhoods/recife")
async def get_recife_neighborhoods_data(
    disease: str = Query("dengue", description="Doença: dengue, chikungunya, zika"),
    metric: str = Query("casos_notificados", description="Métrica"),
    limit_weeks: int = Query(4, description="Últimas N semanas"),
    top_n: int = Query(20, description="Top N bairros"),
    db: AsyncSession = Depends(get_db),
):
    """
    Retorna dados de arboviroses agregados por bairro de Recife.
    Top N bairros com mais casos no período.
    """
    disease_prefix = "dengue" if disease == "dengue" else disease[:4]
    indicator_code = f"{disease_prefix}_{metric}"

    query = text("""
        WITH latest_weeks AS (
            SELECT DISTINCT m.metadata->>'epiweek' AS epiweek
            FROM measurements m
            JOIN indicators i ON m.indicator_id = i.id
            WHERE i.code = :indicator_code AND m.metadata ? 'by_neighborhood'
            ORDER BY epiweek DESC
            LIMIT :limit_weeks
        )
        SELECT
            n.key AS neighborhood,
            SUM(n.value::numeric) AS total_cases,
            COUNT(DISTINCT m.metadata->>'epiweek') AS weeks_count,
            ARRAY[]::text[] AS districts
        FROM measurements m
        JOIN indicators i ON m.indicator_id = i.id
        CROSS JOIN LATERAL jsonb_each_text(m.metadata->'by_neighborhood') AS n(key, value)
        WHERE i.code = :indicator_code
          AND m.metadata->>'epiweek' IN (SELECT epiweek FROM latest_weeks)
        GROUP BY n.key
        ORDER BY total_cases DESC
        LIMIT :top_n
    """)

    result = await db.execute(
        query,
        {"indicator_code": indicator_code, "limit_weeks": limit_weeks, "top_n": top_n},
    )

    neighborhoods = []
    for row in result:
        neighborhoods.append({
            "neighborhood": row.neighborhood,
            "total_cases": int(row.total_cases),
            "weeks_count": row.weeks_count,
            "districts": row.districts,
            "avg_cases_per_week": round(row.total_cases / row.weeks_count, 1) if row.weeks_count > 0 else 0
        })

    return {
        "disease": disease,
        "metric": metric,
        "period": f"Últimas {limit_weeks} semanas epidemiológicas",
        "total_neighborhoods": len(neighborhoods),
        "neighborhoods": neighborhoods,
        "generated_at": datetime.utcnow().isoformat()
    }


@router.get("/sedec/neighborhoods")
async def get_sedec_neighborhoods(
    risk_level: Optional[str] = Query(None, description="Nível de risco: R2, R3, R4"),
    top_n: int = Query(20, description="Top N bairros"),
    db: AsyncSession = Depends(get_db),
):
    """
    Retorna dados de atendimentos da SEDEC (Defesa Civil) agregados por bairro.

    Níveis de risco:
    - R2: Risco Baixo
    - R3: Risco Médio
    - R4: Risco Alto
    """
    # Query para agregar atendimentos SEDEC por bairro (todos os períodos disponíveis)
    if risk_level:
        query = text("""
            SELECT
                m.metadata->>'neighborhood' as neighborhood,
                m.metadata->>'risk_level' as risk_level,
                SUM(m.value) as total_atendimentos,
                COUNT(*) as months_count,
                MIN(m.reference_time) as first_date,
                MAX(m.reference_time) as last_date
            FROM measurements m
            JOIN indicators i ON m.indicator_id = i.id
            WHERE i.code = 'sedec_atendimentos_bairro'
              AND m.metadata->>'risk_level' = :risk_level
            GROUP BY m.metadata->>'neighborhood', m.metadata->>'risk_level'
            ORDER BY total_atendimentos DESC
            LIMIT :top_n
        """)

        params = {"risk_level": risk_level, "top_n": top_n}
    else:
        # Todos os níveis de risco
        query = text("""
            SELECT
                m.metadata->>'neighborhood' as neighborhood,
                json_agg(DISTINCT m.metadata->>'risk_level') as risk_levels,
                SUM(m.value) as total_atendimentos,
                COUNT(*) as months_count,
                MIN(m.reference_time) as first_date,
                MAX(m.reference_time) as last_date
            FROM measurements m
            JOIN indicators i ON m.indicator_id = i.id
            WHERE i.code = 'sedec_atendimentos_bairro'
            GROUP BY m.metadata->>'neighborhood'
            ORDER BY total_atendimentos DESC
            LIMIT :top_n
        """)

        params = {"top_n": top_n}

    result = await db.execute(query, params)

    neighborhoods = []
    for row in result:
        neighborhoods.append({
            "neighborhood": row.neighborhood,
            "total_atendimentos": int(row.total_atendimentos),
            "risk_level": row.risk_level if risk_level else row.risk_levels,
            "months_count": row.months_count,
            "avg_per_month": round(row.total_atendimentos / row.months_count, 1),
            "period": f"{row.first_date.date()} → {row.last_date.date()}"
        })

    return {
        "source": "SEDEC - Secretaria de Defesa Civil do Recife",
        "risk_level_filter": risk_level or "Todos",
        "period": "Todo o período disponível (2024)",
        "total_neighborhoods": len(neighborhoods),
        "neighborhoods": neighborhoods,
        "generated_at": datetime.utcnow().isoformat()
    }


@router.get("/sedec/risk-areas")
async def get_sedec_risk_areas(
    db: AsyncSession = Depends(get_db),
):
    """
    Retorna resumo de áreas de risco por nível (R2, R3, R4) em Recife.
    Dados da SEDEC (Defesa Civil).
    """
    query = text("""
        WITH risk_summary AS (
            SELECT
                i.code as indicator_code,
                i.name as indicator_name,
                SUM(m.value) as total_ocorrencias,
                COUNT(DISTINCT DATE(m.reference_time)) as days_with_data,
                MIN(m.reference_time) as first_date,
                MAX(m.reference_time) as last_date
            FROM measurements m
            JOIN indicators i ON m.indicator_id = i.id
            WHERE i.code LIKE 'sedec_areas_risco_%'
            GROUP BY i.code, i.name
            ORDER BY i.code
        )
        SELECT * FROM risk_summary
    """)

    result = await db.execute(query)

    risk_areas = []
    for row in result:
        risk_areas.append({
            "indicator": row.indicator_code,
            "name": row.indicator_name,
            "total_ocorrencias": int(row.total_ocorrencias),
            "days_with_data": row.days_with_data,
            "avg_per_day": round(row.total_ocorrencias / row.days_with_data, 1),
            "period": f"{row.first_date.date()} → {row.last_date.date()}"
        })

    return {
        "source": "SEDEC - Secretaria de Defesa Civil do Recife",
        "description": "Atendimentos em áreas de risco classificadas por grau",
        "risk_areas": risk_areas,
        "generated_at": datetime.utcnow().isoformat()
    }


# Código SINAN (ID_DISTRIT) → (número do DS, nome). Conferido pelos bairros de
# residência de cada código nos microdados e pela composição oficial dos 8 DS
# (DS VII e VIII foram desmembrados do DS III e do DS VI).
DISTRICTS = {
    "117": (1, "DS I · Centro"),
    "118": (2, "DS II · Norte"),
    "119": (3, "DS III · Noroeste"),
    "120": (4, "DS IV · Oeste"),
    "121": (5, "DS V · Sudoeste"),
    "122": (6, "DS VI · Sul"),
    "546": (7, "DS VII · Noroeste (morros)"),
    "547": (8, "DS VIII · Sul (Ibura/Jordão)"),
}


def get_district_name(district_code: str) -> str:
    return DISTRICTS.get(district_code, (None, f"Distrito {district_code}"))[1]
