"""Equipamentos (Plano de Acompanhamento): leitura, avisos, carga, plano e histórico.

Dados sintéticos com a estrutura do livro real (nenhuma linha real).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import openpyxl
import psycopg
import pytest

from aeq.services.core_catalog import CatalogError, file_sha256
from aeq.services.equipment import (
    SHEET,
    apply_equipment_load,
    plan_equipment_load,
    read_equipment_plan,
)

HEAD = [
    "Nr. LAB",
    "Designação",
    "Marca",
    "Modelo",
    "Imobilizado",
    "Nr. de Série",
    None,
    "D",
    "S",
    "M",
    "A",
    "Outros",
    None,
    "D",
    "S",
    "M",
    "A",
    "Outros",
]
EMPTY10 = [None] * 5


def _row(
    nr: str,
    desig: str,
    model: str,
    serial: Any,
    mnt: list[Any],
    cal: list[Any],
    asset: str = "000123",
) -> list[Any]:
    return [nr, desig, "Marca X", model, asset, serial, None, *mnt, None, *cal]


ROWS = [
    _row(
        "CRL - 101",
        "SISTEMA A - 1",
        "c702",
        "1944-02",
        ["L", "L", "L", None, "2x Ano (E)"],
        EMPTY10,
    ),
    _row(
        "CRL - 103",
        "SISTEMA A - 1",
        "e 801",
        13034.0,
        [None, None, "2x(L)", None, "2x Ano (E)"],
        [None, None, None, None, "2x Ano (E)"],
    ),
    _row(
        "CRL - 016",
        "Centrifuga  [LCIN-072] | SISTEMA A-1",
        "PK-120",
        "305020564",
        [None, None, None, None, "4x Ano (Lr)"],
        EMPTY10,
    ),
    _row(
        "CRL - 040",
        "Banho Maria [LCIN-084]",
        "PRECISDIG",
        2.10110387766e17,
        [None, None, None, None, "Qdo necessário (Lsr)"],
        EMPTY10,
        asset="Microbiologia",
    ),
]


def _xlsx(tmp_path: Path, rows: list[list[Any]], name: str = "plano.xlsx") -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = SHEET
    ws.append([None, None, "Equipamentos"])
    ws.append([None, None, "Plano de Acompanhamento"])
    ws.append(HEAD)
    for r in rows:
        ws.append(r)
    ws.append(["L: Executada pelo Laboratório, com registo no equipamento."])
    p = tmp_path / name
    wb.save(p)
    return p


def _load(conn: psycopg.Connection[Any], path: Path) -> int:
    plan = plan_equipment_load(conn, read_equipment_plan(path))
    return apply_equipment_load(
        conn, plan, file_name=path.name, sha256=file_sha256(path), actor="JC"
    )


def test_leitura_normaliza_designacao_serie_e_plano(tmp_path: Path) -> None:
    lst = read_equipment_plan(_xlsx(tmp_path, ROWS))
    by = {e.internal_number: e for e in lst.items}
    assert set(by) == {"CRL-101", "CRL-103", "CRL-016", "CRL-040"}  # 3 algarismos
    c = by["CRL-016"]
    assert (c.designation, c.location_note, c.lcin_code) == (
        "Centrifuga",
        "SISTEMA A-1",
        "LCIN-072",
    )
    assert by["CRL-103"].serial_number == "13034"
    assert by["CRL-040"].serial_number == "210110387766000000"  # guardado, com aviso
    assert any("confirmar na placa" in w for w in lst.warnings)
    assert by["CRL-040"].asset_number is None
    assert by["CRL-040"].notes == "Imobilizado: Microbiologia"
    keys = {p.key() for p in by["CRL-103"].plan}
    assert keys == {"manutencao:M:2x:L", "manutencao:A:2x:E", "calibracao:A:2x:E"}
    assert {p.key() for p in by["CRL-040"].plan} == {"manutencao:quando_necessario:1x:Lsr"}


def test_periodicidade_desconhecida_recusa_o_ficheiro(tmp_path: Path) -> None:
    bad = [_row("CRL - 1", "X", "Y", "1", [None, None, None, None, "de vez em quando"], EMPTY10)]
    with pytest.raises(CatalogError, match="periodicidade não reconhecida"):
        read_equipment_plan(_xlsx(tmp_path, bad))


def test_nr_lab_repetido_recusa(tmp_path: Path) -> None:
    with pytest.raises(CatalogError, match="repetido"):
        read_equipment_plan(_xlsx(tmp_path, [ROWS[0], ROWS[0]]))


def test_carga_alteracao_de_plano_e_desactivacao(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    _load(conn, _xlsx(tmp_path, ROWS, "v1.xlsx"))
    n = conn.execute("SELECT count(*) FROM instrument WHERE active").fetchone()
    assert n == (4,)
    v2 = [list(r) for r in ROWS[:3]]  # CRL-040 sai
    v2[0][11] = "1x Ano (E)"  # plano do CRL-101 muda
    plan = plan_equipment_load(conn, read_equipment_plan(_xlsx(tmp_path, v2, "v2.xlsx")))
    assert plan.deactivate == ["CRL-040"]
    assert [f for f, _, _ in plan.changed["CRL-101"]] == ["plano"]
    _load(conn, _xlsx(tmp_path, v2, "v2.xlsx"))
    cur = conn.execute(
        "SELECT p.frequency, p.times, p.executor FROM v_instrument_plan_current p "
        "JOIN instrument i ON i.id = p.instrument_id WHERE i.internal_number='CRL-101' "
        "AND p.frequency='A'"
    ).fetchall()
    assert cur == [("A", 1, "E")]
    off = conn.execute("SELECT active FROM instrument WHERE internal_number='CRL-040'")
    assert off.fetchone() == (False,)
    with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
        conn.execute("DELETE FROM instrument WHERE internal_number='CRL-040'")


def test_plano_sobre_equipamento_do_csv_so_actualiza_campos_do_plano(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    conn.execute(
        "INSERT INTO instrument (internal_number, model, serial_number, serial_key, source, "
        "designation) VALUES ('CRL-101', 'c702', '1944-02', '194402', 'csv', 'Analisador')"
    )
    lst = read_equipment_plan(_xlsx(tmp_path, [ROWS[0]]))
    plan = plan_equipment_load(conn, lst)
    assert not plan.new
    # designação/modelo vêm do CSV: o Plano não os altera
    assert {f for f, _, _ in plan.changed["CRL-101"]} == {"asset_number", "plano"}
    _load(conn, _xlsx(tmp_path, [ROWS[0]]))
    row = conn.execute(
        "SELECT designation, asset_number FROM instrument WHERE internal_number='CRL-101'"
    ).fetchone()
    assert row == ("Analisador", "000123")
