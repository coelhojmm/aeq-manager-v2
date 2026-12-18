"""Hipóteses de causa sugeridas por regras (services/hypotheses.py; pedido de 18/12/2026)."""

from __future__ import annotations

from typing import Any

from aeq.services.hypotheses import round_key, suggest

_ID = iter(range(1, 10_000))


def r(
    rnd: str,
    sample: str,
    value: float,
    target: float,
    *,
    inst: str | None = None,
    outcome: str = "aceitavel",
    analyte: int = 1,
    eta: float = 10.0,
    group: str = "peer",
    n: int = 20,
    flags: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "result_key_id": next(_ID),
        "round_label": rnd,
        "sample_label": sample,
        "analyte_code": analyte,
        "analyte_name": f"A{analyte}",
        "instrument": inst,
        "operator": "=",
        "value_numeric": str(value),
        "decision_target": str(target),
        "bias_pct": str((value - target) / target * 100),
        "eta_pct": str(eta),
        "outcome": outcome,
        "decision_group": group,
        "group_n": n,
        "comparison_flags": flags or [],
    }


def rules(rows: list[dict[str, Any]], cur: dict[str, Any]) -> set[int]:
    return {h.regra for h in suggest(rows, cur["result_key_id"])}


def test_ordem_das_rondas() -> None:
    assert sorted(["25/11", "25/2", "24/9"], key=round_key) == ["24/9", "25/2", "25/11"]


def test_unidades_e_troca_de_amostras() -> None:
    a = r("25/1", "S001", 52.0, 5.2, outcome="falha")
    assert 1 in rules([a], a)
    s1 = r("25/1", "S001", 9.9, 5.0, outcome="falha")
    s2 = r("25/1", "S002", 5.05, 10.0, outcome="falha")
    assert 2 in rules([s1, s2], s1)


def test_limitacao_da_avaliacao() -> None:
    a = r("25/1", "S001", 7.0, 5.0, outcome="falha", group="todos", n=4)
    hs = suggest([a], a["result_key_id"])
    assert hs[0].regra == 3 and len(hs[0].evidencia) == 2


def test_sistematico_persistente_e_deriva() -> None:
    rows = [r(f"25/{i}", "S001", 5.0 * (1 + 0.04 * i), 5.0) for i in range(1, 5)]
    rows[-1]["outcome"] = "falha"
    got = rules(rows, rows[-1])
    assert {4, 5} <= got and 9 not in got


def test_proporcional_vs_constante() -> None:
    lo = r("25/1", "S001", 6.0, 5.0, outcome="falha")
    hi = r("25/1", "S002", 24.0, 20.0, outcome="falha")
    assert 6 in rules([lo, hi], lo)
    assert any("proporcional" in h.titulo for h in suggest([lo, hi], lo["result_key_id"]))
    lo2 = r("25/1", "S001", 7.0, 5.0, outcome="falha")
    hi2 = r("25/1", "S002", 22.0, 20.0)
    assert any("constante" in h.titulo for h in suggest([lo2, hi2], lo2["result_key_id"]))


def test_equipamento_especifico_vs_causa_comum() -> None:
    a = r("25/1", "S001", 13.0, 10.0, inst="X1", outcome="falha")
    b = r("25/1", "S001", 10.2, 10.0, inst="X2")
    assert 7 in rules([a, b], a)
    c = r("25/1", "S001", 12.0, 10.0, inst="X2", outcome="falha")
    hs = {h.regra: h for h in suggest([a, c], a["result_key_id"])}
    assert 8 in hs and any("Amplitude" in e for e in hs[8].evidencia)


def test_falha_isolada_nivel_e_mesmo_envio() -> None:
    hist = [r(f"25/{i}", "S001", 5.0 + 0.05 * (-1) ** i, 5.0) for i in range(1, 5)]
    cur = r("25/5", "S001", 6.0, 5.0, outcome="falha")
    hi = r("25/5", "S002", 20.1, 20.0)
    other = r("25/5", "S001", 3.0, 2.0, outcome="falha", analyte=2)
    got = rules([*hist, cur, hi, other], cur)
    assert {9, 10, 11} <= got
