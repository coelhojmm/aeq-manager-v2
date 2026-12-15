from decimal import Decimal as D
from pathlib import Path

from aeq.eta_table import load_eta_table

CSV = """N Testes,Sub Sigla,Nivel,Erro Total,Unidades Et,Rcv,Unidades Rcv,Fonte,Data Update
185 - Beta+hCG, ,1,30.0,%,14.7,%,In House,2023-01-01
185 - Beta+hCG, ,3,20.0,%,10.8,%,In House,2023-01-01
8 - Colesterol Total, ,1,9.0,%,17.2,%,Ricos,2023-01-01
8 - Colesterol Total, ,3,9.0,%,17.1,%,Ricos,2023-01-01
999 - Qualitativo, ,1,,cut-off,,,,
"""


def test_load_and_choose(tmp_path: Path) -> None:
    p = tmp_path / "eta_limites_2026-01-01.csv"
    p.write_text(CSV, encoding="utf-8")
    t = load_eta_table(p)
    assert t.file_name == p.name and len(t.sha256) == 64
    assert t.skipped == 1
    chol = t.choose("8")
    assert chol is not None and chol.eta_pct == D("9.0") and chol.note == ""
    hcg = t.choose("185")
    assert hcg is not None and hcg.eta_pct == D("20.0")  # o mais exigente
    assert "difere entre níveis" in hcg.note
    assert t.choose("3784") is None  # 185 e 3784 nunca se confundem


def test_real_table_is_versioned() -> None:
    p = Path(__file__).resolve().parents[3] / "config" / "eta" / "eta_limites_2026-12-15.csv"
    t = load_eta_table(p)
    for code in ("8", "32", "15", "61", "185", "3784", "4156", "302", "2302"):
        assert t.choose(code) is not None, code
