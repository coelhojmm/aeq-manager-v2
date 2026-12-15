"""Regras de falha do departamento (critérios internos de desempenho AEQ).

Família de regra mais frequente na tabela do departamento (versão de 2026-12-15):

    "VARSR: BIAS > ETa; ANC e/ou VANRSR: BIAS > ETa e ID / SDI > 3,0"

Interpretação adoptada (A CONFIRMAR pelo responsável científico):
  * VARSR  — valor-alvo rastreável a sistema de referência: falha se |BIAS%| > ETa%.
  * ANC / VANRSR — alvo de consenso / não rastreável: falha só se |BIAS%| > ETa% E |SDI| > limite.
  * BIAS% = 100·(x − X)/X (o diff% publicado pelo organizador), comparado em valor absoluto;
    o sinal é preservado no registo (invariante I1).

A avaliação usa lógica de três valores: quando falta um elemento, só se conclui se a conclusão
não depender dele (ex.: num alvo de consenso com |SDI| ≤ limite o resultado é aceitável seja qual
for o ETa, porque a falha exige as duas condições). Caso contrário o resultado fica PENDENTE ou
NÃO AVALIÁVEL — nunca é classificado por omissão.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum


class TargetTraceability(StrEnum):
    REFERENCE = "VARSR"  # rastreável a sistema de referência
    CONSENSUS = "ANC/VANRSR"  # consenso / não rastreável


class Outcome(StrEnum):
    ACCEPTABLE = "aceitável"
    METHOD_FAILURE = "falha (critério do departamento)"
    PENDING_ETA = "pendente: falta ETa"
    NOT_ASSESSABLE = "não avaliável"


@dataclass(frozen=True, slots=True)
class BiasSdiRule:
    """Regra BIAS/SDI com limites explícitos."""

    sdi_limit: Decimal
    eta_pct: Decimal | None = None  # ETa% do analito; None = ainda não definido
    source_text: str = ""

    def evaluate(
        self,
        bias_pct: Decimal | None,
        sdi: Decimal | None,
        traceability: TargetTraceability,
    ) -> tuple[Outcome, str]:
        """Devolve (resultado, justificação legível)."""
        eta = self.eta_pct
        bias_over = None if (bias_pct is None or eta is None) else abs(bias_pct) > eta
        sdi_over = None if sdi is None else abs(sdi) > self.sdi_limit

        if traceability is TargetTraceability.REFERENCE:
            if bias_over is None:
                if bias_pct is None:
                    return Outcome.NOT_ASSESSABLE, "BIAS% não publicado"
                return Outcome.PENDING_ETA, "alvo de referência: decide só o BIAS vs ETa"
            return (
                (Outcome.METHOD_FAILURE, f"|BIAS| {abs(bias_pct)}% > ETa {eta}%")  # type: ignore[arg-type]
                if bias_over
                else (Outcome.ACCEPTABLE, f"|BIAS| ≤ ETa {eta}%")
            )

        # Alvo de consenso: falha exige as duas condições.
        if sdi_over is False:
            return Outcome.ACCEPTABLE, f"|SDI| {abs(sdi)} ≤ {self.sdi_limit}"  # type: ignore[arg-type]
        if bias_over is False:
            return Outcome.ACCEPTABLE, f"|BIAS| {abs(bias_pct)}% ≤ ETa {eta}%"  # type: ignore[arg-type]
        if sdi_over and bias_over:
            return (
                Outcome.METHOD_FAILURE,
                f"|BIAS| {abs(bias_pct)}% > ETa {eta}% e |SDI| {abs(sdi)} > {self.sdi_limit}",  # type: ignore[arg-type]
            )
        if sdi_over and bias_over is None:
            if bias_pct is None:
                return Outcome.NOT_ASSESSABLE, "|SDI| acima do limite mas BIAS% não publicado"
            return Outcome.PENDING_ETA, f"|SDI| {abs(sdi)} > {self.sdi_limit}: decide o ETa"  # type: ignore[arg-type]
        return Outcome.NOT_ASSESSABLE, "SDI/z não publicado e BIAS não permite concluir"


_SDI_LIMIT_RE = re.compile(r"ID\s*/\s*SDI\s*>\s*(\d+(?:[.,]\d+)?)")


def parse_bias_sdi_rule(text: str) -> BiasSdiRule | None:
    """Extrai a regra BIAS/SDI do texto do critério; None se o texto não for dessa família."""
    if "VARSR" not in text or "VANRSR" not in text:
        return None
    match = _SDI_LIMIT_RE.search(text)
    if match is None:
        return None
    return BiasSdiRule(sdi_limit=Decimal(match[1].replace(",", ".")), source_text=text)
