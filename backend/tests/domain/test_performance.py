"""IC de Wilson e rótulos de equipamento do Pareto (funções puras)."""

from __future__ import annotations

from decimal import Decimal

from aeq.services.performance import NO_INSTRUMENT, instrument_label, wilson


def test_wilson_valores_de_referencia() -> None:
    # 0/10: limite superior = z²/(n+z²) = 27,75 %; 1/10: 1,8–40,4 % (Brown et al. 2001).
    assert wilson(0, 10) == (Decimal("0.0"), Decimal("27.8"))
    assert wilson(1, 10) == (Decimal("1.8"), Decimal("40.4"))
    assert wilson(10, 10) == (Decimal("72.2"), Decimal("100.0"))
    assert wilson(0, 0) is None


def test_rotulo_equipamento() -> None:
    resolved = {"equipamento": "CRL-511", "equipamento_modelo": "XR-10"}
    assert instrument_label(resolved) == "CRL-511"
    declared = {"equipamento": "cobas e801", "equipamento_modelo": None}
    assert instrument_label(declared) == "e801 (modelo declarado)"
    assert instrument_label({"equipamento": None, "equipamento_modelo": None}) == NO_INSTRUMENT
