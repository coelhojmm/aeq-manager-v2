"""Registo de métricas AEQ com definição formal (ISO 13528:2022).

Notação: x = resultado do laboratório, X = valor atribuído, σpt = desvio-padrão para avaliação
de aptidão, u(·) = incerteza-padrão, U(·) = incerteza expandida.

Invariantes aplicados:
  I1 — o sinal é sempre preservado; nenhum valor absoluto é guardado como resultado.
  I3 — cada métrica tem a sua definição; SDI não é z, z não é z'.
  I7 — aritmética ``Decimal``; reconciliação com tolerância derivada do arredondamento.

Uma métrica só é calculada quando todos os elementos indispensáveis existem e são válidos.
Caso contrário devolve ``MetricResult`` com ``value=None`` e o motivo — nunca um valor inventado.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal, localcontext
from enum import StrEnum

from aeq.domain.values import Operator, ReportedValue

PRECISION = 34  # dígitos significativos nos cálculos intermédios


class MetricId(StrEnum):
    PERCENT_DIFFERENCE = "D%"
    Z_SCORE = "z"
    Z_PRIME = "z'"
    ZETA = "zeta"
    EN = "En"
    SDI = "SDI"


@dataclass(frozen=True, slots=True)
class MetricDefinition:
    metric: MetricId
    formula: str
    required_inputs: tuple[str, ...]
    reference: str


DEFINITIONS: dict[MetricId, MetricDefinition] = {
    MetricId.PERCENT_DIFFERENCE: MetricDefinition(
        MetricId.PERCENT_DIFFERENCE,
        "100·(x − X)/X",
        ("x", "X"),
        "ISO 13528:2022 (estatísticas de desempenho; confirmar secção)",
    ),
    MetricId.Z_SCORE: MetricDefinition(
        MetricId.Z_SCORE,
        "(x − X)/σpt",
        ("x", "X", "sigma_pt"),
        "ISO 13528:2022 (estatísticas de desempenho; confirmar secção)",
    ),
    MetricId.Z_PRIME: MetricDefinition(
        MetricId.Z_PRIME,
        "(x − X)/√(σpt² + u(X)²)",
        ("x", "X", "sigma_pt", "u_X"),
        "ISO 13528:2022 (estatísticas de desempenho; confirmar secção)",
    ),
    MetricId.ZETA: MetricDefinition(
        MetricId.ZETA,
        "(x − X)/√(u(x)² + u(X)²)",
        ("x", "X", "u_x", "u_X"),
        "ISO 13528:2022 (estatísticas de desempenho; confirmar secção)",
    ),
    MetricId.EN: MetricDefinition(
        MetricId.EN,
        "(x − X)/√(U(x)² + U(X)²)",
        ("x", "X", "U_x", "U_X"),
        "ISO 13528:2022 (estatísticas de desempenho; confirmar secção)",
    ),
    MetricId.SDI: MetricDefinition(
        MetricId.SDI,
        "(x − média do grupo de pares)/SD do grupo de pares",
        ("x", "peer_mean", "peer_sd"),
        "Índice de desvio padrão (convenção dos organizadores; não equivale a z)",
    ),
}


@dataclass(frozen=True, slots=True)
class MetricResult:
    """Resultado do cálculo de uma métrica (valor com sinal, ou motivo de não cálculo)."""

    metric: MetricId
    value: Decimal | None
    inputs: Mapping[str, Decimal | None] = field(default_factory=dict)
    reason: str | None = None

    @property
    def computed(self) -> bool:
        return self.value is not None


def _not_computable(
    metric: MetricId, inputs: Mapping[str, Decimal | None], reason: str
) -> MetricResult:
    return MetricResult(metric=metric, value=None, inputs=dict(inputs), reason=reason)


def _missing(inputs: Mapping[str, Decimal | None]) -> list[str]:
    return [name for name, value in inputs.items() if value is None]


def _sqrt(value: Decimal) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = PRECISION
        return value.sqrt()


# --- Fórmulas puras (assumem entradas válidas) ---------------------------------------------


def _f_percent_difference(x: Decimal, X: Decimal) -> Decimal:
    return Decimal(100) * (x - X) / X


def _f_z(x: Decimal, X: Decimal, sigma_pt: Decimal) -> Decimal:
    return (x - X) / sigma_pt


def _f_z_prime(x: Decimal, X: Decimal, sigma_pt: Decimal, u_X: Decimal) -> Decimal:
    return (x - X) / _sqrt(sigma_pt * sigma_pt + u_X * u_X)


def _f_zeta(x: Decimal, X: Decimal, u_x: Decimal, u_X: Decimal) -> Decimal:
    return (x - X) / _sqrt(u_x * u_x + u_X * u_X)


def _f_en(x: Decimal, X: Decimal, U_x: Decimal, U_X: Decimal) -> Decimal:
    return (x - X) / _sqrt(U_x * U_x + U_X * U_X)


def _f_sdi(x: Decimal, peer_mean: Decimal, peer_sd: Decimal) -> Decimal:
    return (x - peer_mean) / peer_sd


_FORMULAS: dict[MetricId, Callable[..., Decimal]] = {
    MetricId.PERCENT_DIFFERENCE: _f_percent_difference,
    MetricId.Z_SCORE: _f_z,
    MetricId.Z_PRIME: _f_z_prime,
    MetricId.ZETA: _f_zeta,
    MetricId.EN: _f_en,
    MetricId.SDI: _f_sdi,
}

# Entradas que têm de ser estritamente positivas (dispersões e incertezas no denominador).
_POSITIVE_INPUTS = frozenset({"sigma_pt", "peer_sd"})
_NON_NEGATIVE_INPUTS = frozenset({"u_X", "u_x", "U_x", "U_X"})
# Métricas em que a dispersão é o denominador único (permitem verificação com SD censurado).
_SCALE_INPUTS: dict[MetricId, tuple[str, ...]] = {
    MetricId.Z_SCORE: ("sigma_pt",),
    MetricId.SDI: ("peer_sd",),
}


def _validate(metric: MetricId, inputs: Mapping[str, Decimal | None]) -> str | None:
    """Devolve o motivo de invalidade ou ``None`` se as entradas permitem o cálculo."""
    definition = DEFINITIONS[metric]
    unknown = set(inputs) - set(definition.required_inputs)
    if unknown:
        return f"Entradas não previstas para {metric}: {sorted(unknown)}"
    missing = [n for n in definition.required_inputs if inputs.get(n) is None]
    if missing:
        return f"Faltam elementos indispensáveis: {', '.join(missing)}"
    for name in definition.required_inputs:
        value = inputs[name]
        assert value is not None
        if name in _POSITIVE_INPUTS and value <= 0:
            return f"{name} tem de ser > 0 (recebido {value})"
        if name in _NON_NEGATIVE_INPUTS and value < 0:
            return f"{name} não pode ser negativo (recebido {value})"
    if metric is MetricId.PERCENT_DIFFERENCE and inputs["X"] == 0:
        return "D% indefinido quando o valor atribuído X = 0"
    if metric in {MetricId.Z_PRIME, MetricId.ZETA, MetricId.EN}:
        a, b = (definition.required_inputs[2], definition.required_inputs[3])
        if inputs[a] == 0 and inputs[b] == 0:
            return "Denominador nulo: ambas as incertezas/dispersões são 0"
    return None


def compute(metric: MetricId, **inputs: Decimal | None) -> MetricResult:
    """Calcula uma métrica a partir de números exactos (já validados como não censurados)."""
    reason = _validate(metric, inputs)
    if reason is not None:
        return _not_computable(metric, inputs, reason)
    with localcontext() as ctx:
        ctx.prec = PRECISION
        args = [inputs[name] for name in DEFINITIONS[metric].required_inputs]
        value = _FORMULAS[metric](*args)
    return MetricResult(metric=metric, value=value, inputs=dict(inputs))


def compute_from_reported(metric: MetricId, **inputs: ReportedValue | None) -> MetricResult:
    """Calcula a métrica a partir de valores reportados.

    Recusa valores censurados, qualitativos ou ausentes: um resultado "<0,5" não tem D%.
    """
    numbers: dict[str, Decimal | None] = {}
    for name, reported in inputs.items():
        if reported is None:
            numbers[name] = None
            continue
        if not reported.is_exact_number:
            return _not_computable(
                metric,
                {k: (v.number if v else None) for k, v in inputs.items()},
                f"{name} não é um número exacto ({reported.literal!r}: {reported.kind}"
                f"{', censurado' if reported.operator and reported.operator.is_censored else ''})",
            )
        numbers[name] = reported.number
    return compute(metric, **numbers)


def u_x_is_negligible(u_X: Decimal, sigma_pt: Decimal) -> bool:
    """ISO 13528: u(X) é desprezável se u(X) < 0,3·σpt (então z é adequado; senão z')."""
    return u_X < Decimal("0.3") * sigma_pt


# --- Reconciliação: indicador reportado vs recalculado -------------------------------------


class ReconciliationStatus(StrEnum):
    CONSISTENT = "coerente"
    PARTIAL = "coerente (verificação parcial)"
    INCONSISTENT = "incoerente"
    NOT_VERIFIABLE = "não verificável"


@dataclass(frozen=True, slots=True)
class Reconciliation:
    status: ReconciliationStatus
    metric: MetricId
    reported: Decimal | None
    reported_interval: tuple[Decimal, Decimal] | None = None
    recomputed_interval: tuple[Decimal, Decimal] | None = None
    reason: str | None = None


def reconcile(
    metric: MetricId, reported: ReportedValue, **inputs: ReportedValue | None
) -> Reconciliation:
    """Verifica se o indicador publicado pelo organizador é coerente com os valores publicados.

    Método (aritmética de intervalos):
      1. cada entrada x publicada com d casas decimais representa o intervalo x ± 0,5·10^-d;
      2. a métrica é avaliada em todos os vértices desse hipercubo. Todas as fórmulas do
         registo são monótonas em cada variável no domínio válido (denominador de sinal
         constante), pelo que o mínimo e o máximo estão num vértice;
      3. o indicador publicado também representa um intervalo pelo seu arredondamento;
      4. coerente ⇔ os dois intervalos intersectam-se.

    A tolerância deriva exclusivamente das casas decimais publicadas — não é arbitrária.
    """
    if not reported.is_exact_number or reported.number is None:
        return Reconciliation(
            ReconciliationStatus.NOT_VERIFIABLE,
            metric,
            None,
            reason="Indicador publicado não numérico",
        )
    rh = reported.rounding_half_width
    assert rh is not None
    rep_interval = (reported.number - rh, reported.number + rh)

    bounds: dict[str, tuple[Decimal, Decimal]] = {}
    open_zero: set[str] = set()  # dispersões censuradas "<a": intervalo (0, a], 0 excluído
    for name, value in inputs.items():
        if (
            value is not None
            and value.number is not None
            and value.operator in (Operator.LT, Operator.LE)
            and name in _SCALE_INPUTS.get(metric, ())
            and value.number > 0
        ):
            # Ex.: SD impresso "<0.1" ⇒ 0 < SD ≤ 0,1. Permite uma verificação unilateral.
            bounds[name] = (Decimal(0), value.number)
            open_zero.add(name)
            continue
        if value is None or not value.is_exact_number or value.number is None:
            return Reconciliation(
                ReconciliationStatus.NOT_VERIFIABLE,
                metric,
                reported.number,
                rep_interval,
                reason=f"Entrada {name} indisponível ou não exacta",
            )
        h = value.rounding_half_width
        assert h is not None
        low, high = value.number - h, value.number + h
        if name in _POSITIVE_INPUTS or name in _NON_NEGATIVE_INPUTS:
            low = max(low, Decimal(0))
        bounds[name] = (low, high)

    if metric is MetricId.PERCENT_DIFFERENCE and bounds["X"][0] <= 0 <= bounds["X"][1]:
        return Reconciliation(
            ReconciliationStatus.NOT_VERIFIABLE,
            metric,
            reported.number,
            rep_interval,
            reason="Intervalo de X inclui 0",
        )
    for name in (_POSITIVE_INPUTS & bounds.keys()) - open_zero:
        if bounds[name][0] <= 0:
            return Reconciliation(
                ReconciliationStatus.NOT_VERIFIABLE,
                metric,
                reported.number,
                rep_interval,
                reason=f"Intervalo de {name} inclui 0",
            )

    names = list(bounds)
    values: list[Decimal] = []
    for corner in itertools.product(*(bounds[n] for n in names)):
        point = dict(zip(names, corner, strict=True))
        zero_scale = [n for n in open_zero if point[n] == 0]
        if zero_scale:
            # Limite quando a dispersão → 0⁺: (x − alvo)/SD → ±∞ com o sinal do numerador.
            centre = "X" if "X" in point else "peer_mean"
            numerator = point["x"] - point[centre]
            if numerator != 0:
                values.append(Decimal("Infinity") if numerator > 0 else Decimal("-Infinity"))
            continue
        result = compute(metric, **point)
        if result.value is None:
            return Reconciliation(
                ReconciliationStatus.NOT_VERIFIABLE,
                metric,
                reported.number,
                rep_interval,
                reason=result.reason,
            )
        values.append(result.value)
    rec_interval = (min(values), max(values))

    overlaps = rec_interval[0] <= rep_interval[1] and rep_interval[0] <= rec_interval[1]
    partial = any(v.is_infinite() for v in rec_interval)
    if not overlaps:
        status = ReconciliationStatus.INCONSISTENT
    elif partial:
        status = ReconciliationStatus.PARTIAL
    else:
        status = ReconciliationStatus.CONSISTENT
    return Reconciliation(
        status,
        metric,
        reported.number,
        rep_interval,
        rec_interval,
    )
