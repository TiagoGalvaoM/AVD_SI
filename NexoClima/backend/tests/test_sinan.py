import struct
from datetime import date

import pytest

from app.ingestion.datasus_dbc import DBCError, blast, read_dbf
from app.ingestion.sinan_leptospirose import aggregate_weekly, epiweek_sunday


def test_blast_reference_vector():
    # exemplo do blast.c (zlib/contrib): 00 04 82 24 25 8f 80 7f -> "AIAIAIAIAIAIA"
    assert blast(bytes.fromhex("000482242 58f807f".replace(" ", ""))) == b"AIAIAIAIAIAIA"


def test_blast_rejects_coded_literals():
    with pytest.raises(DBCError):
        blast(bytes([1, 4, 0, 0]))


def _dbf(fields, records):
    header_len = 32 + 32 * len(fields) + 1
    rec_len = 1 + sum(n for _, n in fields)
    h = bytearray(32)
    h[0] = 3
    h[4:12] = struct.pack("<IHH", len(records), header_len, rec_len)
    for name, n in fields:
        d = bytearray(32)
        d[: len(name)] = name.encode()
        d[11] = ord("C")
        d[16] = n
        h += d
    h += b"\x0d"
    body = b"".join(
        b" " + b"".join(v.encode().ljust(n) for v, (_, n) in zip(r, fields)) for r in records
    )
    return bytes(h) + body


def test_read_dbf_selects_columns_and_strips():
    dbf = _dbf([("ID_MN_RESI", 6), ("CLASSI_FIN", 1)], [("261160", "1"), ("355030", "2")])
    rows = list(read_dbf(dbf, {"ID_MN_RESI"}))
    assert rows == [{"ID_MN_RESI": "261160"}, {"ID_MN_RESI": "355030"}]


def test_epiweek_sunday():
    assert epiweek_sunday(date(2024, 1, 3)) == date(2023, 12, 31)  # quarta -> domingo anterior
    assert epiweek_sunday(date(2024, 1, 7)) == date(2024, 1, 7)  # domingo


def test_aggregate_weekly_counts_and_zero_fills():
    recs = [
        {"DT_SIN_PRI": "20240102", "CLASSI_FIN": "1", "ANT_CB_LAM": "1", "EVOLUCAO": "1"},
        {"DT_SIN_PRI": "20240103", "CLASSI_FIN": "2", "ANT_CB_LAM": "9", "EVOLUCAO": "2"},
        {"DT_SIN_PRI": "", "DT_NOTIFIC": "20240116", "CLASSI_FIN": "1"},
        {"DT_SIN_PRI": "lixo", "DT_NOTIFIC": ""},
    ]
    w = aggregate_weekly(recs, date(2023, 12, 31), date(2024, 1, 20))
    assert list(w.index.strftime("%Y-%m-%d")) == ["2023-12-31", "2024-01-07", "2024-01-14"]
    assert w.loc["2023-12-31"].to_dict() == {"notificados": 2, "confirmados": 1, "enchente": 1, "obitos": 1}
    assert w.loc["2024-01-07"].sum() == 0
    assert w.loc["2024-01-14", "confirmados"] == 1
