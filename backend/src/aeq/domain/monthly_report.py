"""Indicadores do relatório mensal do Core Laboratorial.

% falhas do método = 100 × falhas do método / respostas tratadas.

Regras aprovadas pelo responsável científico:
  * não submissões ficam FORA do denominador e têm taxa própria;
  * resultados educativos ficam FORA do denominador (decisão de 14/12/2026);
  * denominador 0 ⇒ "não aplicável" (``None``), nunca 0 %.

Regra AINDA NÃO DECIDIDA (por isso é parâmetro obrigatório, sem valor por defeito):
  * incluir resultados não avaliados pelo organizador no denominador?
Reavaliações: conta-se uma resposta uma única vez (grão = resposta), com a avaliação vigente.
Taxa de não submissão: PROPOSTA = não submetidas / (tratadas + não submetidas); a validar.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from aeq.domain.taxonomy import FailureCategory


class ResponseStatus(StrEnum):
    SUBMITTED_EVALUATED = "submetida e avaliada"
    NOT_SUBMITTED = "não submetida"
    NOT_EVALUATED = "não avaliada pelo organizador"
    EDUCATIONAL = "educativa"


@dataclass(frozen=True, slots=True)
class Response:
    """Uma resposta ao organizador (grão: programa × ronda × amostra × analito)."""

    response_key: str
    analyte_code: int
    assay_key: str  # identifica o ensaio (programa × ronda × analito) para contar ensaios com falha
    status: ResponseStatus
    failed: bool  # falha segundo a avaliação vigente do organizador
    failure_category: FailureCategory | None = None


@dataclass(frozen=True, slots=True)
class DenominatorPolicy:
    include_not_evaluated: bool
    include_educational: bool = False  # decidido: educativos fora (14/12/2026)


@dataclass(frozen=True, slots=True)
class MonthlyIndicators:
    responses_handled: int
    not_submitted: int
    method_failures: int
    administrative_failures: int
    external_failures: int
    undetermined_failures: int
    unclassified_failures: int
    assays_with_failures: int
    method_failure_rate_pct: Decimal | None
    not_submitted_rate_pct: Decimal | None


class DuplicateResponseError(ValueError):
    pass


def compute_monthly(responses: Iterable[Response], policy: DenominatorPolicy) -> MonthlyIndicators:
    items = list(responses)
    keys = [r.response_key for r in items]
    if len(keys) != len(set(keys)):
        # Defesa contra multiplicação de linhas (bloqueio 1): o grão tem de ser único.
        raise DuplicateResponseError("Respostas duplicadas no grão declarado")

    def in_denominator(r: Response) -> bool:
        if r.status is ResponseStatus.SUBMITTED_EVALUATED:
            return True
        if r.status is ResponseStatus.EDUCATIONAL:
            return policy.include_educational
        if r.status is ResponseStatus.NOT_EVALUATED:
            return policy.include_not_evaluated
        return False  # não submetida

    handled = [r for r in items if in_denominator(r)]
    failed = [r for r in handled if r.failed]
    by_cat = {cat: sum(1 for r in failed if r.failure_category is cat) for cat in FailureCategory}
    unclassified = sum(1 for r in failed if r.failure_category is None)
    not_submitted = sum(1 for r in items if r.status is ResponseStatus.NOT_SUBMITTED)

    def pct(num: int, den: int) -> Decimal | None:
        return None if den == 0 else Decimal(100) * Decimal(num) / Decimal(den)

    return MonthlyIndicators(
        responses_handled=len(handled),
        not_submitted=not_submitted,
        method_failures=by_cat[FailureCategory.ANALYTICAL],
        administrative_failures=by_cat[FailureCategory.ADMINISTRATIVE],
        external_failures=by_cat[FailureCategory.EXTERNAL],
        undetermined_failures=by_cat[FailureCategory.UNDETERMINED],
        unclassified_failures=unclassified,
        assays_with_failures=len({r.assay_key for r in failed}),
        method_failure_rate_pct=pct(by_cat[FailureCategory.ANALYTICAL], len(handled)),
        not_submitted_rate_pct=pct(not_submitted, len(handled) + not_submitted),
    )
