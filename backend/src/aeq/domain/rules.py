"""Regras de falha do departamento (critérios internos de desempenho AEQ).

Família de regra mais frequente na tabela do departamento (versão de 2026-12-15):

    "VARSR: BIAS > ETa; ANC e/ou VANRSR: BIAS > ETa e ID / SDI > 3,0"

Fonte: Plano de AEQ do departamento (secção 4.1, versão de 2017-04-17):
  * VARSR — valores-alvo rastreáveis a sistemas de referência: critério único |BIAS%| > ETa%.
  * ANC e/ou VANRSR — amostras não comutáveis e/ou valores-alvo não rastreáveis (consenso):
    critério duplo |BIAS%| > ETa% E |SDI| > limite, com grupo de comparação de pelo menos
    10 laboratórios (ideal ≥ 20).
  * Grupo com menos de 10 laboratórios (ou n desconhecido): o SDI não é válido como critério.
    Interpretação adoptada (A CONFIRMAR): só o BIAS pode concluir; |BIAS| ≤ ETa → aceitável;
    |BIAS| > ETa → requer avaliação técnica (nunca falha nem aceitação automáticas).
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


def _fmt(value: Decimal) -> str:
    """Texto da justificação: valores publicados ficam como impressos; calculados → 2 decimais."""
    exp = value.as_tuple().exponent
    if isinstance(exp, int) and exp < -2:
        return str(value.quantize(Decimal("0.01")))
    return str(value)


class TargetTraceability(StrEnum):
    REFERENCE = "VARSR"  # rastreável a sistema de referência
    CONSENSUS = "ANC/VANRSR"  # consenso / não rastreável


class Outcome(StrEnum):
    ACCEPTABLE = "aceitável"
    METHOD_FAILURE = "falha (critério do departamento)"
    PENDING_ETA = "pendente: falta ETa"
    NOT_ASSESSABLE = "não avaliável"
    TECHNICAL_REVIEW = "requer avaliação técnica"


@dataclass(frozen=True, slots=True)
class BiasSdiRule:
    """Regra BIAS/SDI com limites explícitos."""

    sdi_limit: Decimal
    eta_pct: Decimal | None = None  # ETa% do analito; None = ainda não definido
    source_text: str = ""
    min_group_n: int = 10  # Plano de AEQ 4.1 b): mínimo 10 laboratórios no grupo

    def evaluate(
        self,
        bias_pct: Decimal | None,
        sdi: Decimal | None,
        traceability: TargetTraceability,
        group_n: int | None = None,
    ) -> tuple[Outcome, str]:
        """Devolve (resultado, justificação legível).

        group_n: número de laboratórios do grupo de comparação (só conta no alvo de consenso).
        """
        eta = self.eta_pct
        bias_over = None if (bias_pct is None or eta is None) else abs(bias_pct) > eta
        sdi_over = None if sdi is None else abs(sdi) > self.sdi_limit

        if traceability is TargetTraceability.REFERENCE:
            if bias_over is None:
                if bias_pct is None:
                    return Outcome.NOT_ASSESSABLE, "BIAS% não publicado"
                return Outcome.PENDING_ETA, "alvo de referência: decide só o BIAS vs ETa"
            return (
                (Outcome.METHOD_FAILURE, f"|BIAS| {_fmt(abs(bias_pct))}% > ETa {eta}%")  # type: ignore[arg-type]
                if bias_over
                else (Outcome.ACCEPTABLE, f"|BIAS| ≤ ETa {eta}%")
            )

        # Alvo de consenso com grupo pequeno: o SDI não é critério válido.
        if group_n is None or group_n < self.min_group_n:
            small = f"grupo com n={group_n if group_n is not None else '?'} < {self.min_group_n}"
            if bias_over is False:
                return Outcome.ACCEPTABLE, f"|BIAS| {_fmt(abs(bias_pct))}% ≤ ETa {eta}% ({small})"  # type: ignore[arg-type]
            if bias_over:
                return (
                    Outcome.TECHNICAL_REVIEW,
                    f"|BIAS| {_fmt(abs(bias_pct))}% > ETa {eta}% e {small}: SDI não é válido",  # type: ignore[arg-type]
                )
            if bias_pct is None:
                return Outcome.NOT_ASSESSABLE, f"BIAS% não publicado ({small})"
            return Outcome.PENDING_ETA, f"{small}: decide só o BIAS vs ETa"

        # Alvo de consenso: falha exige as duas condições.
        if sdi_over is False:
            return Outcome.ACCEPTABLE, f"|SDI| {_fmt(abs(sdi))} ≤ {self.sdi_limit}"  # type: ignore[arg-type]
        if bias_over is False:
            return Outcome.ACCEPTABLE, f"|BIAS| {_fmt(abs(bias_pct))}% ≤ ETa {eta}%"  # type: ignore[arg-type]
        if sdi_over and bias_over:
            return (
                Outcome.METHOD_FAILURE,
                f"|BIAS| {_fmt(abs(bias_pct))}% > ETa {eta}% e "  # type: ignore[arg-type]
                f"|SDI| {_fmt(abs(sdi))} > {self.sdi_limit}",  # type: ignore[arg-type]
            )
        if sdi_over and bias_over is None:
            if bias_pct is None:
                return Outcome.NOT_ASSESSABLE, "|SDI| acima do limite mas BIAS% não publicado"
            return Outcome.PENDING_ETA, f"|SDI| {_fmt(abs(sdi))} > {self.sdi_limit}: decide o ETa"  # type: ignore[arg-type]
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


# --- Resultados censurados ("<a", "≤a", ">a", "≥a") ----------------------------------------
#
# Um resultado censurado não é um número: "<0,5" diz apenas que o valor está em [0; 0,5]. Nunca
# se lhe atribui o limite como se fosse o valor, nem se usa o D%/z que o organizador possa ter
# calculado a partir dele. Em vez disso avalia-se a regra nos dois extremos do intervalo de
# valores possíveis (concentrações ≥ 0): se a conclusão é a mesma em todo o intervalo, é essa;
# caso contrário o resultado é NÃO AVALIÁVEL. A regra é monótona em |BIAS| e |SDI|, por isso
# basta avaliar o melhor e o pior caso (o pior caso de ">a" é um valor arbitrariamente alto).

_UNBOUNDED = Decimal("1E12")


def censored_interval(operator: str, bound: Decimal) -> tuple[Decimal, Decimal]:
    """Intervalo de valores compatíveis com um resultado censurado (concentração ≥ 0)."""
    if operator in ("<", "≤"):
        return Decimal(0), bound
    if operator in (">", "≥"):
        return bound, _UNBOUNDED
    raise ValueError(f"operador não censurado: {operator!r}")


def evaluate_censored(
    rule: BiasSdiRule,
    operator: str,
    bound: Decimal,
    target: Decimal | None,
    sd: Decimal | None,
    traceability: TargetTraceability,
    group_n: int | None,
) -> tuple[Outcome, str, Decimal | None, Decimal | None]:
    """Avalia um resultado censurado. Devolve (resultado, justificação, BIAS%, SDI) no melhor
    caso (o mais próximo do alvo), para registo; o sinal é preservado."""
    literal = f"{operator}{bound}"
    if target is None or target == 0:
        return Outcome.NOT_ASSESSABLE, f"resultado censurado ({literal}) sem alvo", None, None
    low, high = censored_interval(operator, bound)
    if low <= target <= high:
        return (
            Outcome.NOT_ASSESSABLE,
            f"resultado censurado ({literal}) compatível com o alvo {target}: não se conclui",
            None,
            None,
        )
    best, worst = (high, low) if high < target else (low, high)

    def metrics(x: Decimal) -> tuple[Decimal, Decimal | None]:
        b = Decimal(100) * (x - target) / target
        s = None if sd is None or sd == 0 else (x - target) / sd
        return b, s

    b_best, s_best = metrics(best)
    b_worst, s_worst = metrics(worst)
    o_best, why_best = rule.evaluate(b_best, s_best, traceability, group_n)
    o_worst, _ = rule.evaluate(b_worst, s_worst, traceability, group_n)
    if o_best is o_worst:
        return (
            o_best,
            f"resultado censurado ({literal}); em todo o intervalo: {why_best}",
            (b_best),
            s_best,
        )
    return (
        Outcome.NOT_ASSESSABLE,
        f"resultado censurado ({literal}): a conclusão depende do valor real "
        f"({o_best.value} no melhor caso, {o_worst.value} no pior)",
        b_best,
        s_best,
    )
