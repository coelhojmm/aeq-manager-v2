"""Critérios de aceitação com vigência e score normalizado pela especificação.

S = (x − X) / L_adm, em que L_adm é o limite admissível em unidades do analito.
|S| ≤ 1 ⇒ dentro da especificação. O sinal de S é sempre o sinal de (x − X) (invariante I1).

O critério do organizador define a classificação oficial; os restantes conjuntos (Rili-BÄK,
CLIA, variabilidade biológica, estado da arte, interno) geram sinais internos identificados
pela sua origem (invariante I3).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum


class CriterionSource(StrEnum):
    ORGANIZER = "organizador"
    RILIBAEK = "Rili-BÄK"
    CLIA = "CLIA"
    BIOLOGICAL_VARIATION = "variabilidade biológica"
    STATE_OF_THE_ART = "estado da arte"
    INTERNAL = "interno"


class CombineRule(StrEnum):
    """Como combinar um limite absoluto e um percentual, quando ambos existem."""

    GREATER_OF = "o maior"  # ex.: CLIA "±X % ou ±Y unidades, o que for maior"
    LESSER_OF = "o menor"
    ONLY = "único"  # só um dos dois definido


class CriterionError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class AcceptanceCriterion:
    """Limite admissível para um analito, numa unidade, durante um período de vigência."""

    source: CriterionSource
    analyte_code: int
    unit: str
    valid_from: date
    valid_to: date | None = None
    percent: Decimal | None = None
    absolute: Decimal | None = None
    combine: CombineRule = CombineRule.ONLY
    reference: str = ""
    approved: bool = False  # um critério interno só produz sinais depois de aprovado

    def __post_init__(self) -> None:
        if self.percent is None and self.absolute is None:
            raise CriterionError("Critério sem limite percentual nem absoluto")
        if self.percent is not None and self.percent <= 0:
            raise CriterionError("Limite percentual tem de ser > 0")
        if self.absolute is not None and self.absolute <= 0:
            raise CriterionError("Limite absoluto tem de ser > 0")
        both = self.percent is not None and self.absolute is not None
        if both and self.combine is CombineRule.ONLY:
            raise CriterionError("Com limite absoluto e percentual, indicar a regra de combinação")
        if not both and self.combine is not CombineRule.ONLY:
            raise CriterionError("Regra de combinação só se aplica com os dois limites")
        if self.valid_to is not None and self.valid_to < self.valid_from:
            raise CriterionError("Fim de vigência anterior ao início")

    def is_valid_on(self, day: date) -> bool:
        return self.valid_from <= day and (self.valid_to is None or day <= self.valid_to)

    def allowable_limit(self, target: Decimal) -> Decimal:
        """Limite admissível em unidades do analito para o valor atribuído ``target``."""
        candidates: list[Decimal] = []
        if self.percent is not None:
            candidates.append(abs(target) * self.percent / Decimal(100))
        if self.absolute is not None:
            candidates.append(self.absolute)
        lesser = self.combine is CombineRule.LESSER_OF
        limit = min(candidates) if lesser else max(candidates)
        if limit <= 0:
            raise CriterionError(
                "Limite admissível nulo (valor atribuído 0 com critério só percentual)"
            )
        return limit


@dataclass(frozen=True, slots=True)
class NormalizedScore:
    value: Decimal | None
    limit: Decimal | None
    source: CriterionSource
    within: bool | None
    reason: str | None = None


def normalized_score(
    x: Decimal | None,
    target: Decimal | None,
    criterion: AcceptanceCriterion,
    *,
    on: date,
    unit: str,
) -> NormalizedScore:
    """Calcula S = (x − X)/L_adm, com sinal.

    Recusa unidade diferente, critério fora de vigência ou critério interno não aprovado.
    """

    def fail(reason: str) -> NormalizedScore:
        return NormalizedScore(None, None, criterion.source, None, reason)

    if x is None or target is None:
        return fail("Resultado ou valor atribuído em falta")
    if unit != criterion.unit:
        return fail(f"Unidade {unit!r} diferente da do critério {criterion.unit!r}")
    if not criterion.is_valid_on(on):
        return fail(f"Critério fora de vigência em {on.isoformat()}")
    if criterion.source is not CriterionSource.ORGANIZER and not criterion.approved:
        return fail("Critério interno ainda não aprovado")
    try:
        limit = criterion.allowable_limit(target)
    except CriterionError as exc:
        return fail(str(exc))
    score = (x - target) / limit
    return NormalizedScore(score, limit, criterion.source, abs(score) <= 1)
