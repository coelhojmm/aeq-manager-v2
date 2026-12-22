"""Correcção do equipamento declarado no relatório (e602 → e801; decisões de 17 e 19/12/2026)."""

from pathlib import Path

from aeq.services import instrument_alias as ia


def test_tabela_versionada_corrige_e602_para_e801() -> None:
    for scheme, analyte in (("L13", "Troponin I"), ("L15", "hCG free ß subunit"), ("L15", "HE4")):
        shown, alias = ia.declared("LABQUALITY", scheme, analyte, "e602")
        assert shown == "e801" and alias is not None and alias.decided_by == "José Coelho"


def test_sem_correccao_devolve_o_literal(tmp_path: Path) -> None:
    assert ia.declared("LABQUALITY", "L15", "CEA", "cobas e801") == ("cobas e801", None)
    assert ia.declared("LABQUALITY", "L15", "CEA", None) == (None, None)
    vazio = tmp_path / "nada.csv"
    assert ia.declared("LABQUALITY", "L13", "Troponin I", "e602", path=vazio) == ("e602", None)


def test_l5_corrige_c502_para_c702() -> None:
    shown, alias = ia.declared("LABQUALITY", "L5", "Bile acids", "cobas c502")
    assert shown == "c702"
    assert alias is not None and "cobas c502" in alias.note


def test_l6_corrige_c502_para_c702() -> None:
    shown, alias = ia.declared("LABQUALITY", "L6", "Angiotensin-converting enzyme", "cobas c502")
    assert shown == "c702"
    assert alias is not None and "cobas c502" in alias.note
