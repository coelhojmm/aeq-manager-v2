"""Equipamentos a partir do CSV da aplicação de gestão: identidade, datas e substituições.

Dados sintéticos (estrutura igual à exportação real).
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import psycopg
import pytest

from aeq.services.core_catalog import CatalogError, file_sha256
from aeq.services.equipment_registry import (
    apply_registry_load,
    plan_registry_load,
    read_registry_csv,
)

HEAD = (
    "N Areas,N Fornecedor,Equipamento,Numero,Modulo,Designacao,Nserie,Robotica,"
    "Inicio Servico,Obsoleto,Fim Servico"
)
ROWS = [
    "Imunologia,Roche,e602,302,Cobas 8000-3,Imuno,16L8-13,1,2017-01-01,True,2024-04-08",
    "Imunologia,Roche,e801,302,Cobas 8000-3,Imuno,18U0-03,1,2024-03-20,False,",
    "Hematologia,Stago,STA R Evolution Max 230V,602,Coag,Coag,0000006229,1,2026-03-11,False,",
    "Manual,Manual,Manual,999,Manual,Manual,default,0,,False,",
]


def _csv(tmp_path: Path, rows: list[str], name: str = "eq.csv") -> Path:
    p = tmp_path / name
    p.write_text("\n".join([HEAD, *rows]) + "\n", encoding="utf-8")
    return p


def _load(conn: psycopg.Connection[Any], path: Path) -> int:
    items, warnings = read_registry_csv(path)
    plan = plan_registry_load(conn, items, warnings)
    return apply_registry_load(
        conn, plan, file_name=path.name, sha256=file_sha256(path), actor="JC"
    )


def test_leitura_ignora_manual_e_avisa_sobreposicao(tmp_path: Path) -> None:
    items, warnings = read_registry_csv(_csv(tmp_path, ROWS))
    assert [(i.internal_number, i.model) for i in items] == [
        ("CRL-302", "e602"),
        ("CRL-302", "e801"),
        ("CRL-602", "STA R Evolution Max 230V"),
    ]
    assert items[0].service_end == date(2024, 4, 8) and items[0].obsolete
    assert any("sobreposição" in w and "CRL-302" in w for w in warnings)


def test_fim_antes_do_inicio_recusa(tmp_path: Path) -> None:
    bad = ["Q,R,c702,101,L1,X,AB-1,1,2024-05-01,True,2024-01-01"]
    with pytest.raises(CatalogError, match="anterior ao início"):
        read_registry_csv(_csv(tmp_path, bad))


def test_mesmo_numero_dois_equipamentos_e_equipamento_em_servico_na_data(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    _load(conn, _csv(tmp_path, ROWS))

    def on(d: str) -> list[str]:
        rows = conn.execute(
            "SELECT model FROM instruments_in_service('CRL-302', %s) ORDER BY model", (d,)
        ).fetchall()
        return [r[0] for r in rows]

    assert on("2023-06-01") == ["e602"]
    assert on("2024-03-25") == ["e602", "e801"]  # sobreposição: atribuição manual
    assert on("2025-01-15") == ["e801"]


def test_zeros_a_esquerda_nao_criam_equipamento_novo(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    _load(conn, _csv(tmp_path, ROWS, "v1.csv"))
    v2 = [r.replace("0000006229", "6229") for r in ROWS]
    items, w = read_registry_csv(_csv(tmp_path, v2, "v2.csv"))
    plan = plan_registry_load(conn, items, w)
    assert not plan.new
    assert list(plan.changed) == [("CRL-602", "6229")]


def test_equipamento_que_sai_do_csv_fica_inactivo(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    _load(conn, _csv(tmp_path, ROWS, "v1.csv"))
    _load(conn, _csv(tmp_path, ROWS[:2], "v2.csv"))
    act = conn.execute("SELECT active FROM instrument WHERE internal_number='CRL-602'")
    assert act.fetchone() == (False,)


def test_correccao_de_numero_confirmada(tmp_path: Path) -> None:
    rows = ["Imunologia,Roche,e801,306,Cobas 8000-3,Imuno,18U0-04,1,2024-04-11,False,"]
    items, warnings = read_registry_csv(
        _csv(tmp_path, rows), corrections={("CRL-306", "18U004"): "CRL-307"}
    )
    assert items[0].internal_number == "CRL-307"
    assert any("corrigido para CRL-307" in w for w in warnings)


def test_ficheiro_de_correccoes_do_projecto() -> None:
    from aeq.services.equipment_registry import load_number_corrections

    assert load_number_corrections()[("CRL-306", "18U004")] == "CRL-307"
