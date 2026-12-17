"""Procura na tabela de critérios por (código interno, código do organizador)."""

from __future__ import annotations

from pathlib import Path

from aeq.services.criteria_table import load_criteria_table

CSV = """Org,Cod Org,Cod Core,Criterio Falha,Inativo
ECAT,406,E38,"VARSR: BIAS > ETa; ANC e/ou VANRSR: BIAS > ETa e ID / SDI > 3,0",False
ECAT,413,E38,"VARSR: BIAS > ETa; ANC e/ou VANRSR: BIAS > ETa e ID / SDI > 3,0",True
ECAT,"202, 406, 413",E38,"regra agregada antiga",True
ECAT,416,E67,"VARSR: BIAS > ETa; ANC e/ou VANRSR: BIAS > ETa e ID / SDI > 2,0",False
LABQUALITY,5462,L72,Critérios qualitativos,True
"""


def _table(tmp_path: Path):  # type: ignore[no-untyped-def]
    p = tmp_path / "c.csv"
    p.write_text(CSV, encoding="utf-8")
    return load_criteria_table(p)


def test_linha_agregada_inactiva_nao_ganha(tmp_path: Path) -> None:
    t = _table(tmp_path)
    row, note = t.find("E38", "406")
    assert row is not None and row["Cod Org"] == "406" and note == ""
    # 413 só tem linhas inactivas, mas a do próprio código é a escolhida (fica inactiva)
    row, _ = t.find("E38", "413")
    assert row is not None and row["Cod Org"] == "413"


def test_correspondencia_so_pelo_codigo_interno(tmp_path: Path) -> None:
    t = _table(tmp_path)
    row, note = t.find("E67", "1001")  # 416 = referência antiga do 1001
    assert row is not None and "ID / SDI > 2,0" in row["Criterio Falha"]
    assert note == "correspondência só pelo código interno"


def test_sem_codigo_e_sem_linha(tmp_path: Path) -> None:
    t = _table(tmp_path)
    assert t.find(None, "1") == (None, "programa sem código interno")
    assert t.find("X9", "1")[0] is None
    row, note = t.find("L72", "9999")
    assert row is not None and note.startswith("só há linhas inactivas")
