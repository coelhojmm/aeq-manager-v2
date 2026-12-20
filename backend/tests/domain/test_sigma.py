"""Sigma AEQ: valores da especificação (secções 5, 7 e 10) e propriedades."""

from __future__ import annotations

from itertools import pairwise
from math import erfc, sqrt
from pathlib import Path

import pytest

from aeq.domain.sigma import sigma_aeq, sigma_from_p


def _independent_sigma(p: float) -> float:
    """Implementação independente: inverte a cauda superior Q(z) = erfc(z/√2)/2 por bissecção."""
    lo, hi = -10.0, 10.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if erfc(mid / sqrt(2)) / 2 > p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2 + 1.5


def r2(v: float | None) -> float | None:
    return None if v is None else round(v, 2)


@pytest.mark.parametrize(
    ("f", "n", "sigma", "ci_pct", "ci_sigma"),
    [
        (1, 12, 2.88, (1.49, 35.39), (1.87, 3.67)),
        (1, 100, 3.83, (0.18, 5.45), (3.10, 4.42)),
        (10, 1000, 3.83, (0.54, 1.83), (3.59, 4.05)),
        (100, 10000, 3.83, (0.82, 1.21), (3.75, 3.90)),
        (2, 100, 3.55, (0.55, 7.00), (2.98, 4.04)),
    ],
)
def test_tabela_da_especificacao(
    f: int, n: int, sigma: float, ci_pct: tuple[float, float], ci_sigma: tuple[float, float]
) -> None:
    r = sigma_aeq(f, n, binomial_ok=True)
    assert r.status == "estimated" and r2(r.sigma) == sigma
    assert r.ci_p is not None and r.ci_sigma is not None
    assert (round(r.ci_p[0] * 100, 2), round(r.ci_p[1] * 100, 2)) == ci_pct
    assert (r2(r.ci_sigma[0]), r2(r.ci_sigma[1])) == ci_sigma
    assert r.sigma == pytest.approx(_independent_sigma(f / n), abs=1e-9)


def test_exemplo_mensal_e_sinal_e_escala() -> None:
    r = sigma_aeq(2, 100, binomial_ok=True)
    assert r.dpmo == pytest.approx(20000) and r.z == pytest.approx(2.05375, abs=1e-5)
    assert sigma_from_p(0.025) == pytest.approx(3.45996, abs=1e-5)  # deteta perda do sinal
    assert sigma_from_p(3.4e-6) == pytest.approx(6.0, abs=1e-3)
    assert sigma_from_p(0.0668072) == pytest.approx(3.0, abs=1e-6)


def test_situacoes_especiais() -> None:
    none = sigma_aeq(0, 0, binomial_ok=True)
    assert none.status == "no_data" and none.p is None and none.ci_p is None
    z12 = sigma_aeq(0, 12, binomial_ok=True)
    assert z12.status == "zero_failures" and z12.sigma is None and z12.dpmo == 0
    assert z12.ci_p is not None and round(z12.ci_p[1] * 100, 2) == 24.25
    assert z12.ci_sigma is not None and r2(z12.ci_sigma[0]) == 2.20 and z12.ci_sigma[1] is None
    z1000 = sigma_aeq(0, 1000, binomial_ok=True)
    assert z1000.ci_sigma is not None and r2(z1000.ci_sigma[0]) == 4.17
    allf = sigma_aeq(10, 10, binomial_ok=True)
    assert allf.status == "all_failures" and allf.sigma is None and allf.dpmo == 1_000_000
    assert allf.ci_sigma is not None and allf.ci_sigma[1] is not None and allf.ci_sigma[0] is None
    for f, n in [(-1, 5), (6, 5), (1, -1)]:
        with pytest.raises(ValueError):
            sigma_aeq(f, n, binomial_ok=True)
    with pytest.raises(ValueError):
        sigma_aeq(1.0, 5, binomial_ok=True)  # type: ignore[arg-type]


def test_ic_omitido_com_motivo() -> None:
    r = sigma_aeq(2, 100, binomial_ok=False, omitted_reason="conjunto heterogéneo")
    assert r.sigma is not None and r.ci_p is None and r.ci_omitted_reason == "conjunto heterogéneo"


def test_monotonia_e_precisao() -> None:
    sigmas = [sigma_aeq(f, 100, binomial_ok=False).sigma for f in range(1, 100)]
    assert all(a is not None and b is not None and a > b for a, b in pairwise(sigmas))
    small, big = sigma_aeq(1, 100, binomial_ok=True), sigma_aeq(100, 10000, binomial_ok=True)
    assert small.sigma == pytest.approx(big.sigma)
    assert small.ci_p and big.ci_p and big.ci_p[1] - big.ci_p[0] < small.ci_p[1] - small.ci_p[0]


def test_agregacao_soma_e_nao_media() -> None:
    m1, m2 = sigma_aeq(1, 20, binomial_ok=False), sigma_aeq(1, 80, binomial_ok=False)
    both = sigma_aeq(2, 100, binomial_ok=False)
    assert r2(m1.sigma) == 3.14 and r2(m2.sigma) == 3.74 and r2(both.sigma) == 3.55
    assert m1.sigma is not None and m2.sigma is not None
    assert r2((m1.sigma + m2.sigma) / 2) == 3.44  # a média engana


def test_limite_do_plano_configuravel(tmp_path: Path) -> None:
    """Pedido de 20/12/2026: 4 % de falhas no Plano de AEQ → 3,25 σ; valor lido do ficheiro."""
    from aeq.services.sigma_report import LIMIT_FILE, load_plan_limit

    lim = load_plan_limit(LIMIT_FILE)
    assert lim is not None
    assert lim["pct_falhas_max"] == 4.0
    assert round(lim["sigma_min"], 2) == 3.25
    f = tmp_path / "limite.json"
    f.write_text('{"pct_falhas_max": 1, "rotulo": "X"}', encoding="utf-8")
    other = load_plan_limit(f)
    assert other is not None and round(other["sigma_min"], 2) == 3.83 and other["rotulo"] == "X"
    assert load_plan_limit(tmp_path / "nao_existe.json") is None
    f.write_text('{"pct_falhas_max": 0}', encoding="utf-8")
    with pytest.raises(ValueError):
        load_plan_limit(f)
