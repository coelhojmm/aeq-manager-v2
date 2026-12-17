"""Catálogo de análises do CORE (listagem Edeia): leitura, diferenças, carga e histórico.

Dados sintéticos (nenhuma linha da listagem real do laboratório).
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import openpyxl
import psycopg
import pytest

from aeq.services.core_catalog import (
    CatalogError,
    apply_core_load,
    file_sha256,
    plan_core_load,
    read_edeia_listing,
    unmatched_analytes,
)

HEADER = [
    "Cod.Analise",
    "Sigla",
    "Nome",
    "Descrição",
    "Amostra",
    "Ult. Modificação",
    "Metodo",
    "Grupos de trabalho",
]


def _xlsx(tmp_path: Path, rows: list[list[Any]], name: str = "edeia.xlsx") -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(HEADER)
    for r in rows:
        ws.append(r)
    p = tmp_path / name
    wb.save(p)
    return p


ROWS: list[list[Any]] = [
    [
        "1",
        "Glucose",
        "Glicose",
        "Glicose",
        "T.Soro-Gel",
        datetime(2026, 2, 18, 17, 37, 46),
        "Hexoquinase",
        "GRUPO_B; GRUPO_A; ",
    ],
    ["185", "Beta+hCG", "hCG total", None, "T.Soro-Gel", None, None, "GRUPO_A"],
    ["3784", "Beta hCG Livre", "Beta hCG livre", None, None, None, None, None],
    ["128H", "Teste H", "Análise com sufixo", None, None, None, None, None],
]


def _load(conn: psycopg.Connection[Any], path: Path, actor: str = "JC") -> int:
    plan = plan_core_load(conn, read_edeia_listing(path))
    return apply_core_load(conn, plan, file_name=path.name, sha256=file_sha256(path), actor=actor)


def test_leitura_normaliza_e_aceita_codigos_com_sufixo(tmp_path: Path) -> None:
    rows = read_edeia_listing(_xlsx(tmp_path, ROWS))
    assert [r.edeia_code for r in rows] == ["1", "185", "3784", "128H"]
    assert rows[0].work_groups == ("GRUPO_A", "GRUPO_B")  # ordenado, sem vazios
    assert rows[0].edeia_modified_at == datetime(2026, 2, 18, 17, 37, 46)


@pytest.mark.parametrize(
    ("rows", "msg"),
    [
        ([["1", "A", "a"], ["1", "B", "b"]], "repetido"),
        ([["12 X", "A", "a"]], "inválido"),
        ([["7", "", "a"]], "sem sigla"),
    ],
)
def test_leitura_recusa_listagens_invalidas(
    tmp_path: Path, rows: list[list[Any]], msg: str
) -> None:
    with pytest.raises(CatalogError, match=msg):
        read_edeia_listing(_xlsx(tmp_path, rows))


def test_leitura_exige_colunas_obrigatorias(tmp_path: Path) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["Cod.Analise", "Nome"])
    ws.append(["1", "Glicose"])
    p = tmp_path / "x.xlsx"
    wb.save(p)
    with pytest.raises(CatalogError, match="Sigla"):
        read_edeia_listing(p)


def test_primeira_carga_cria_tudo_com_historico(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    load_id = _load(conn, _xlsx(tmp_path, ROWS))
    n = conn.execute("SELECT count(*) FROM core_analysis WHERE active").fetchone()
    assert n is not None and n[0] == 4
    row = conn.execute(
        "SELECT n_rows, n_new, n_changed, loaded_by FROM catalog_load WHERE id=%s", (load_id,)
    ).fetchone()
    assert row == (4, 4, 0, "JC")
    h = conn.execute("SELECT count(*) FROM core_analysis_history WHERE field='*'").fetchone()
    assert h is not None and h[0] == 4


def test_segunda_carga_altera_desactiva_e_reactiva(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    _load(conn, _xlsx(tmp_path, ROWS, "v1.xlsx"))
    # v2: sigla da glicose muda; 3784 desaparece; nova análise 999
    v2 = [list(r) for r in ROWS if r[0] != "3784"]
    v2[0][1] = "GLU"
    v2.append(["999", "Nova", "Análise nova", None, None, None, None, None])
    plan = plan_core_load(conn, read_edeia_listing(_xlsx(tmp_path, v2, "v2.xlsx")))
    assert [a.edeia_code for a in plan.new] == ["999"]
    assert plan.changed == {"1": [("sigla", "Glucose", "GLU")]}
    assert plan.deactivate == ["3784"]
    _load(conn, _xlsx(tmp_path, v2, "v2.xlsx"))
    act = conn.execute("SELECT active FROM core_analysis WHERE edeia_code='3784'").fetchone()
    assert act == (False,)
    # v3: 3784 volta → reactivada, com registo no histórico
    plan3 = plan_core_load(conn, read_edeia_listing(_xlsx(tmp_path, [*v2, ROWS[2]], "v3.xlsx")))
    assert plan3.reactivate == ["3784"] and not plan3.new
    _load(conn, _xlsx(tmp_path, [*v2, ROWS[2]], "v3.xlsx"))
    hist = conn.execute(
        "SELECT field, old_value, new_value FROM core_analysis_history "
        "WHERE edeia_code='3784' ORDER BY id"
    ).fetchall()
    assert hist == [("*", None, "criada"), ("active", "true", "false"), ("active", "false", "true")]


def test_carga_sem_diferencas_e_recusada(conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    p = _xlsx(tmp_path, ROWS)
    _load(conn, p)
    with pytest.raises(CatalogError, match="Sem diferenças"):
        _load(conn, p)


def test_catalogo_nao_se_apaga_e_historico_imutavel(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    _load(conn, _xlsx(tmp_path, ROWS))
    with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
        conn.execute("DELETE FROM core_analysis WHERE edeia_code='1'")
    with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
        conn.execute("UPDATE core_analysis_history SET new_value='x'")


def test_analitos_da_avaliacao_sem_correspondencia_no_catalogo(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    conn.execute(
        "INSERT INTO analyte (code, name) VALUES (185, 'hCG'), (4242, 'Fora') "
        "ON CONFLICT DO NOTHING"
    )
    _load(conn, _xlsx(tmp_path, ROWS))
    assert (4242, "Fora") in unmatched_analytes(conn)
    assert all(code != 185 for code, _ in unmatched_analytes(conn))
