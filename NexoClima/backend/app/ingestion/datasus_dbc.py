"""
Leitura dos arquivos .dbc do DATASUS em Python puro (sem dependências).

Um .dbc é um arquivo DBF (dBase) cujo cabeçalho fica intacto e cujo corpo é
comprimido com o algoritmo "implode" da PKWare (Data Compression Library).
Layout: [cabeçalho DBF][4 bytes de CRC][corpo comprimido].

O descompressor é uma tradução do `blast.c` de Mark Adler (zlib/contrib),
com tabelas de decodificação por consulta para ser rápido o bastante em Python.
"""
from __future__ import annotations

import struct
from datetime import date
from typing import Iterator

MAXBITS = 13

# Comprimentos dos códigos de Huffman em forma compacta (blast.c):
# cada byte = (repetições - 1) << 4 | comprimento
_LENLEN = bytes([2, 35, 36, 53, 38, 23])
_DISTLEN = bytes([2, 20, 53, 230, 247, 151, 248])
_BASE = (3, 2, 4, 5, 6, 7, 8, 9, 10, 12, 16, 24, 40, 72, 136, 264)
_EXTRA = (0, 0, 0, 0, 0, 0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8)


class DBCError(ValueError):
    pass


def _expand(rep: bytes) -> list[int]:
    lengths: list[int] = []
    for b in rep:
        lengths.extend([b & 15] * ((b >> 4) + 1))
    return lengths


def _table(rep: bytes) -> tuple[list[tuple[int, int]], int]:
    """Tabela de consulta: padrão de bits (lidos LSB primeiro) -> (símbolo, nbits).

    O blast inverte os bits do código e o lê do bit mais significativo para o
    menos; aqui isso é pré-calculado para todos os prefixos de `width` bits."""
    lengths = _expand(rep)
    width = max(lengths)
    count = [0] * (MAXBITS + 1)
    for L in lengths:
        count[L] += 1
    # ordem canônica (por comprimento, depois por símbolo)
    order = sorted((L, s) for s, L in enumerate(lengths) if L)
    table: list[tuple[int, int]] = [(-1, 0)] * (1 << width)
    first, idx, code_of_len = 0, 0, {}
    for L in range(1, MAXBITS + 1):
        code_of_len[L] = first
        first = (first + count[L]) << 1
    next_code = dict(code_of_len)
    for L, sym in order:
        code = next_code[L]
        next_code[L] += 1
        inv = code ^ ((1 << L) - 1)
        rev = int(f"{inv:0{L}b}"[::-1], 2)
        for hi in range(1 << (width - L)):
            table[rev | (hi << L)] = (sym, L)
        idx += 1
    return table, width


_LENTAB = _table(_LENLEN)
_DISTTAB = _table(_DISTLEN)


def blast(data: bytes) -> bytes:
    """Descomprime um fluxo PKWare DCL implode."""
    n = len(data)
    pos = 0
    buf = 0  # bits pendentes, LSB = próximo bit
    cnt = 0

    def need(k: int) -> None:
        nonlocal buf, cnt, pos
        while cnt < k:
            byte = data[pos] if pos < n else 0
            pos += 1
            buf |= byte << cnt
            cnt += 8

    def bits(k: int) -> int:
        nonlocal buf, cnt
        need(k)
        v = buf & ((1 << k) - 1)
        buf >>= k
        cnt -= k
        return v

    def decode(tab: tuple[list[tuple[int, int]], int]) -> int:
        nonlocal buf, cnt
        table, width = tab
        need(width)
        sym, L = table[buf & ((1 << width) - 1)]
        if sym < 0:
            raise DBCError("código de Huffman inválido")
        buf >>= L
        cnt -= L
        return sym

    lit = bits(8)
    dictbits = bits(8)
    if lit != 0:
        raise DBCError("literais codificados não suportados (DATASUS usa literais crus)")
    if dictbits not in (4, 5, 6):
        raise DBCError(f"tamanho de dicionário inválido: {dictbits}")

    out = bytearray()
    while True:
        if pos > n + 4:
            raise DBCError("fluxo comprimido truncado")
        if bits(1):
            sym = decode(_LENTAB)
            length = _BASE[sym] + bits(_EXTRA[sym])
            if length == 519:  # fim do fluxo
                break
            s = 2 if length == 2 else dictbits
            dist = (decode(_DISTTAB) << s) + bits(s) + 1
            if dist > len(out):
                raise DBCError("distância aponta antes do início")
            start = len(out) - dist
            if dist >= length:
                out += out[start : start + length]
            else:  # cópia sobreposta
                for i in range(length):
                    out.append(out[start + i])
        else:
            out.append(bits(8))
    return bytes(out)


def dbc_to_dbf(raw: bytes) -> bytes:
    if len(raw) < 12:
        raise DBCError("arquivo curto demais")
    header_size = raw[8] | (raw[9] << 8)
    return raw[:header_size] + blast(raw[header_size + 4 :])


# --------------------------------------------------------------------------- DBF
def read_dbf(dbf: bytes, columns: set[str] | None = None, encoding: str = "latin-1") -> Iterator[dict]:
    """Itera os registros de um DBF como dicionários de strings (sem espaços)."""
    nrec, header_len, rec_len = struct.unpack("<IHH", dbf[4:12])
    fields = []
    off = 32
    rec_pos = 1  # byte 0 do registro = marcador de exclusão
    while dbf[off] != 0x0D:
        name = dbf[off : off + 11].split(b"\x00", 1)[0].decode("ascii")
        flen = dbf[off + 16]
        fields.append((name, rec_pos, flen))
        rec_pos += flen
        off += 32
    if rec_pos != rec_len:
        raise DBCError(f"cabeçalho inconsistente: campos somam {rec_pos}, registro tem {rec_len}")
    wanted = [f for f in fields if columns is None or f[0] in columns]
    expected = header_len + nrec * rec_len
    if len(dbf) < expected:
        raise DBCError(f"DBF incompleto: {len(dbf)} de {expected} bytes")
    for i in range(nrec):
        base = header_len + i * rec_len
        if dbf[base] == 0x2A:  # registro excluído
            continue
        yield {
            name: dbf[base + p : base + p + ln].decode(encoding, "replace").strip()
            for name, p, ln in wanted
        }


def parse_date(v: str) -> date | None:
    """Datas do SINAN: AAAAMMDD."""
    if len(v) != 8 or not v.isdigit():
        return None
    try:
        return date(int(v[:4]), int(v[4:6]), int(v[6:]))
    except ValueError:
        return None
