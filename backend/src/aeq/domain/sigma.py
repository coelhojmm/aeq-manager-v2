"""Sigma AEQ por falhas do método (especificação de José Coelho, v1.0, 18/12/2026).

Contagem de defeitos → DPMO → Sigma na escala de curto prazo da tabela de Westgard:

    p = F/N;  DPMO = 10⁶ · p;  Z = Φ⁻¹(1 − p);  σ = Z + 1,5 = 1,5 − Φ⁻¹(p)

* uma cauda: F já conta desvios positivos e negativos; nunca dividir p por 2;
* +1,5 é convenção de apresentação (coluna «Sigma Short Term»), não uma deriva medida;
* σ só é finito para 0 < F < N: com F = 0 ou F = N o Sigma pontual é nulo (sem teto de 6 σ,
  sem 0,5 falhas artificiais) e mostra-se o IC da taxa;
* IC de Wilson bilateral 95 % sem correção de continuidade; os limites do Sigma obtêm-se
  pela ordem inversa: [1,5 − Φ⁻¹(U), 1,5 − Φ⁻¹(L)]; um extremo infinito é ``None``;
* agregar SEMPRE ΣF/ΣN — nunca a média dos Sigmas nem das percentagens.

A fórmula analítica (ETa − |bias|)/CV NÃO é usada aqui.
Sem arredondamento: arredonda-se só na apresentação.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from math import sqrt
from statistics import NormalDist
from typing import Any

NORMAL = NormalDist()
SHIFT = 1.5
Z975 = NORMAL.inv_cdf(0.975)
VERSION = "sigma-aeq/1"


@dataclass(frozen=True)
class SigmaResult:
    failures: int
    opportunities: int
    shift: float
    status: str  # no_data | zero_failures | all_failures | estimated
    p: float | None
    percent: float | None
    dpmo: float | None
    z: float | None
    sigma: float | None
    ci_method: str | None
    ci_p: tuple[float, float] | None
    ci_sigma: tuple[float | None, float | None] | None
    ci_omitted_reason: str | None

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["ci_p"] = list(self.ci_p) if self.ci_p else None
        d["ci_sigma"] = list(self.ci_sigma) if self.ci_sigma else None
        return d


def wilson_interval(f: int, n: int) -> tuple[float, float]:
    """IC de Wilson bilateral 95 % (proporção, 0–1), sem correção de continuidade."""
    p = f / n
    den = 1 + Z975 * Z975 / n
    centre = (p + Z975 * Z975 / (2 * n)) / den
    half = Z975 * sqrt(p * (1 - p) / n + Z975 * Z975 / (4 * n * n)) / den
    lo = 0.0 if f == 0 else max(0.0, centre - half)
    hi = 1.0 if f == n else min(1.0, centre + half)
    return lo, hi


def sigma_from_p(p: float) -> float:
    """σ = 1,5 − Φ⁻¹(p), para 0 < p < 1."""
    return SHIFT - NORMAL.inv_cdf(p)


def sigma_aeq(
    f: int, n: int, *, binomial_ok: bool, omitted_reason: str | None = None
) -> SigmaResult:
    """Sigma AEQ para F falhas em N oportunidades (respostas únicas avaliáveis e decididas).

    ``binomial_ok`` = os pressupostos binomiais (independência, probabilidade comum) são
    defensáveis para o conjunto; se não, o IC é omitido e ``omitted_reason`` explica porquê.
    """
    if type(f) is not int or type(n) is not int or not 0 <= f <= n:
        raise ValueError(f"Contagens inválidas para Sigma AEQ: F={f!r}, N={n!r}")
    if n == 0:
        return SigmaResult(
            f, n, SHIFT, "no_data", None, None, None, None, None, None, None, None, None
        )
    p = f / n
    z: float | None = None
    sigma: float | None = None
    if f == 0:
        status = "zero_failures"
    elif f == n:
        status = "all_failures"
    else:
        status = "estimated"
        z = -NORMAL.inv_cdf(p)
        sigma = z + SHIFT
    ci_p: tuple[float, float] | None = None
    ci_s: tuple[float | None, float | None] | None = None
    method: str | None = None
    reason: str | None = None
    if binomial_ok:
        lo, hi = wilson_interval(f, n)
        ci_p = (lo, hi)
        ci_s = (sigma_from_p(hi) if hi < 1 else None, sigma_from_p(lo) if lo > 0 else None)
        method = "wilson_95_two_sided"
    else:
        reason = omitted_reason or "pressupostos binomiais não verificados"
    return SigmaResult(
        f, n, SHIFT, status, p, 100 * p, 1_000_000 * p, z, sigma, method, ci_p, ci_s, reason
    )
