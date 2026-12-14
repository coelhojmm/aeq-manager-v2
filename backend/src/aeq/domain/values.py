"""Modelo de valor único para resultados AEQ.

Invariantes aplicados (docs/INVARIANTES.md):
  I5 — preservar o literal, o operador e a unidade original; ausência não é zero.
  I7 — aritmética decimal (``Decimal``), nunca vírgula flutuante;
       casas decimais reportadas preservadas.

Este módulo é Python puro: não acede à base de dados, à rede nem à interface.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum


class Operator(StrEnum):
    """Operador associado a um valor numérico reportado."""

    EQ = "="
    LT = "<"
    LE = "≤"
    GT = ">"
    GE = "≥"

    @property
    def is_censored(self) -> bool:
        """Um valor censurado (<, ≤, >, ≥) não é um número exacto."""
        return self is not Operator.EQ


class ValueKind(StrEnum):
    """Natureza do valor reportado."""

    QUANTITATIVE = "quantitativo"
    QUALITATIVE = "qualitativo"
    MISSING = "ausente"


class ValueParseError(ValueError):
    """O texto não pôde ser interpretado de forma inequívoca."""


# Sinónimos de operadores encontrados em PDFs (ASCII e Unicode).
_OPERATOR_TOKENS: dict[str, Operator] = {
    "<=": Operator.LE,
    "=<": Operator.LE,
    "≤": Operator.LE,
    "⩽": Operator.LE,
    ">=": Operator.GE,
    "=>": Operator.GE,
    "≥": Operator.GE,
    "⩾": Operator.GE,
    "<": Operator.LT,
    ">": Operator.GT,
    "=": Operator.EQ,
}

# Textos que significam ausência de valor. NUNCA são convertidos em zero.
_MISSING_TOKENS = frozenset({"", "-", "—", "–", "n/a", "na", "nd", "n.d.", "nr", "not reported"})

# Número com sinal opcional; aceita vírgula ou ponto decimal, mas não separadores de milhares
# ambíguos. Ex.: "12,30", "-0.5", "1e-3" não é aceite (notação científica rejeitada de propósito).
_NUMBER_RE = re.compile(r"^(?P<sign>[+\-−]?)(?P<int>\d+)(?:[.,](?P<frac>\d+))?$")


@dataclass(frozen=True, slots=True)
class ReportedValue:
    """Valor tal como reportado, com a sua projecção numérica.

    Attributes:
        literal: texto original, sem alterações (evidência).
        kind: quantitativo, qualitativo ou ausente.
        operator: operador; ``None`` quando o valor não é quantitativo.
        number: número em ``Decimal`` com as casas decimais reportadas (ex.: ``Decimal("12.30")``).
        decimals: número de casas decimais reportadas (zeros finais contam).
        qualitative: código qualitativo normalizado (maiúsculas), quando aplicável.
    """

    literal: str
    kind: ValueKind
    operator: Operator | None = None
    number: Decimal | None = None
    decimals: int | None = None
    qualitative: str | None = None

    @property
    def is_exact_number(self) -> bool:
        """Verdadeiro só para valores quantitativos não censurados."""
        return (
            self.kind is ValueKind.QUANTITATIVE
            and self.operator is Operator.EQ
            and self.number is not None
        )

    @property
    def rounding_half_width(self) -> Decimal | None:
        """Meia unidade da última casa decimal reportada (incerteza de arredondamento)."""
        if self.decimals is None:
            return None
        return Decimal(5).scaleb(-(self.decimals + 1))


def parse_number(text: str) -> tuple[Decimal, int]:
    """Converte texto numérico em ``(Decimal, casas_decimais)`` sem perder zeros finais.

    Aceita vírgula ou ponto como separador decimal. Rejeita separadores de milhares,
    notação científica e qualquer ambiguidade, em vez de adivinhar.
    """
    cleaned = text.strip().replace(" ", "").replace(" ", "")
    match = _NUMBER_RE.match(cleaned)
    if match is None:
        raise ValueParseError(f"Número não reconhecido: {text!r}")
    sign = "-" if match["sign"] in {"-", "−"} else ""
    frac = match["frac"] or ""
    digits = f"{sign}{match['int']}" + (f".{frac}" if frac else "")
    try:
        value = Decimal(digits)
    except InvalidOperation as exc:  # pragma: no cover - a regex já garante o formato
        raise ValueParseError(f"Número inválido: {text!r}") from exc
    return value, len(frac)


def parse_reported_value(
    text: str | None,
    *,
    qualitative_vocabulary: frozenset[str] | None = None,
) -> ReportedValue:
    """Interpreta um valor reportado num relatório AEQ.

    Regras:
      * ``None`` ou marcadores de ausência → ``ValueKind.MISSING`` (nunca zero).
      * operador opcional no início (``<``, ``≤``, ``<=``, ``>``, ``≥``, ``>=``).
      * número com vírgula ou ponto decimal; zeros finais preservados.
      * se ``qualitative_vocabulary`` for dado, os termos nele são aceites como qualitativos;
        qualquer outro texto não numérico gera ``ValueParseError`` (não se adivinha).
    """
    literal = "" if text is None else text
    stripped = literal.strip()

    if stripped.lower() in _MISSING_TOKENS:
        return ReportedValue(literal=literal, kind=ValueKind.MISSING)

    operator = Operator.EQ
    rest = stripped
    for token in sorted(_OPERATOR_TOKENS, key=len, reverse=True):
        if rest.startswith(token):
            operator = _OPERATOR_TOKENS[token]
            rest = rest[len(token) :].strip()
            break

    try:
        number, decimals = parse_number(rest)
    except ValueParseError:
        if operator is Operator.EQ and qualitative_vocabulary is not None:
            code = stripped.upper()
            if code in qualitative_vocabulary:
                return ReportedValue(literal=literal, kind=ValueKind.QUALITATIVE, qualitative=code)
        raise

    return ReportedValue(
        literal=literal,
        kind=ValueKind.QUANTITATIVE,
        operator=operator,
        number=number,
        decimals=decimals,
    )
