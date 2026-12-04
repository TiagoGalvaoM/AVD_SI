from datetime import date

import numpy as np
import pandas as pd

from app.analytics import district_analysis as da
from app.ingestion import recife_arbo_microdata as rm


def test_read_csv_any_handles_both_delimiters_and_quotes():
    a = rm.read_csv_any(b"nu,dt_sin_pri,id_distrit\n1,2024-03-05,117.0\n")
    b = rm.read_csv_any('"nu";"DT_DIAGNOSTICO_SINTOMA";"co_distrito_residencia"\n"1";"2017-01-01";"546"\n'.encode("latin-1"))
    assert a[0]["id_distrit"] == "117.0"
    assert b[0]["dt_diagnostico_sintoma"] == "2017-01-01"


def test_normalize_classification_district_and_filters():
    recs = [
        {"id_agravo": "A90", "id_mn_resi": "261160", "dt_sin_pri": "2024-03-05", "id_distrit": "117.0", "classi_fin": "10"},
        {"id_agravo": "A90", "id_mn_resi": "261160", "dt_sin_pri": "2024-03-06", "id_distrit": "999", "classi_fin": "5.0"},
        {"id_agravo": "A90", "id_mn_resi": "260790", "dt_sin_pri": "2024-03-06", "id_distrit": "117", "classi_fin": "10"},
        {"id_agravo": "A90", "id_mn_resi": "261160", "dt_sin_pri": "1950-01-01", "id_distrit": "117", "classi_fin": "10"},
        {"id_agravo": "A920", "id_mn_resi": "261160", "dt_sin_pri": "2024-03-06", "id_distrit": "117", "classi_fin": "13"},
    ]
    rows, dropped = rm.normalize(recs, "dengue", 2024)
    assert [r["status"] for r in rows] == ["confirmado", "descartado"]
    assert rows[0]["district"] == "117" and rows[1]["district"] == ""
    assert rows[0]["week"] == date(2024, 3, 3)  # domingo da SE
    assert dropped["fora de Recife"] == 1 and dropped["data de sintomas fora do período"] == 1
    assert sum(v for k, v in dropped.items() if k.startswith("agravo")) == 1


def test_zika_and_chik_codes():
    z, _ = rm.normalize([{"co_cid": "A928", "dt_sin_pri": "2016-02-01", "classi_fin": "1"}], "zika", 2016)
    c, _ = rm.normalize([{"co_cid": "A92", "dt_sin_pri": "2016-02-01", "classi_fin": "13"}], "chikungunya", 2016)
    zc, dz = rm.normalize([{"co_cid": "A928", "dt_sin_pri": "2016-02-01", "classi_fin": "13"}], "chikungunya", 2016)
    assert z[0]["status"] == "confirmado" and c[0]["status"] == "confirmado"
    assert not zc and dz  # zika nunca entra como chikungunya


def test_week_from_code():
    assert rm.week_from_code("202401.0") == date(2023, 12, 31)
    assert rm.week_from_code("202553") is not None
    assert rm.week_from_code("abc") is None


def test_aggregate_weekly_fills_zeros_and_city_total():
    rows = [
        {"disease": "dengue", "week": date(2024, 1, 7), "district": "117", "status": "confirmado"},
        {"disease": "dengue", "week": date(2024, 1, 21), "district": "118", "status": "descartado"},
        {"disease": "dengue", "week": date(2024, 1, 21), "district": "", "status": "outro"},
    ]
    w = rm.aggregate_weekly(rows, date(2024, 1, 1), date(2024, 1, 31))
    city = w[w["district"] == "all"].set_index("week")
    assert list(city["notified"]) == [0, 1, 0, 2, 0]
    assert city["confirmed"].sum() == 1 and city["discarded"].sum() == 1
    assert w[w["district"] == "117"]["notified"].sum() == 1


def test_point_in_polygon_with_hole():
    square = [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]]
    hole = [[4, 4], [6, 4], [6, 6], [4, 6], [4, 4]]
    feats = [{"properties": {"cdistscodi": 3}, "geometry": {"type": "Polygon", "coordinates": [square, hole]}}]
    assert da.district_of(2, 2, feats) == 3
    assert da.district_of(5, 5, feats) is None
    assert da.district_of(20, 2, feats) is None


def test_peak_week_equal_weight_per_year():
    idx = pd.date_range("2016-01-03", "2020-12-27", freq="7D")
    cases = pd.Series(1.0, index=idx)
    woy = np.array([(d.dayofyear - 1) // 7 + 1 for d in idx])
    cases[(idx.year == 2016) & (woy == 12)] = 5000  # epidemia num ano só
    cases[(idx.year != 2016) & (woy == 20)] = 40
    # 4 anos com pico na SE 20 vencem 1 ano de epidemia na SE 12 (com a média simples, venceria a SE 12)
    assert abs(da._peak_week(cases) - 20) <= 1
