from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aeq.domain.values import (
    Operator,
    ValueKind,
    ValueParseError,
    parse_reported_value,
)


@pytest.mark.parametrize(
    ("text", "number", "decimals"),
    [
        ("12,30", Decimal("12.30"), 2),
        ("12.30", Decimal("12.30"), 2),
        ("0,050", Decimal("0.050"), 3),
        ("-3,4", Decimal("-3.4"), 1),
        ("−3,4", Decimal("-3.4"), 1),  # sinal menos Unicode
        ("7", Decimal("7"), 0),
    ],
)
def test_parse_preserva_zeros_finais_e_sinal(text: str, number: Decimal, decimals: int) -> None:
    v = parse_reported_value(text)
    assert v.kind is ValueKind.QUANTITATIVE
    assert v.operator is Operator.EQ
    assert v.number == number
    assert str(v.number) == str(number)  # zeros finais preservados
    assert v.decimals == decimals
    assert v.literal == text


@pytest.mark.parametrize(
    ("text", "op"),
    [
        ("<0,5", Operator.LT),
        ("≤ 0,5", Operator.LE),
        ("<=0.5", Operator.LE),
        (">100", Operator.GT),
        ("≥100", Operator.GE),
        (">= 100", Operator.GE),
    ],
)
def test_censurados(text: str, op: Operator) -> None:
    v = parse_reported_value(text)
    assert v.operator is op
    assert v.operator.is_censored
    assert not v.is_exact_number


@pytest.mark.parametrize("text", [None, "", "  ", "-", "—", "N/A", "nd", "NR"])
def test_ausencia_nunca_e_zero(text: str | None) -> None:
    v = parse_reported_value(text)
    assert v.kind is ValueKind.MISSING
    assert v.number is None
    assert not v.is_exact_number


@pytest.mark.parametrize("text", ["1.234,5", "1,234.5", "1e-3", "12,3,4", "abc", "12 mg/dL"])
def test_ambiguidade_e_rejeitada(text: str) -> None:
    with pytest.raises(ValueParseError):
        parse_reported_value(text)


def test_qualitativo_so_com_vocabulario() -> None:
    vocab = frozenset({"POSITIVO", "NEGATIVO"})
    v = parse_reported_value("Positivo", qualitative_vocabulary=vocab)
    assert v.kind is ValueKind.QUALITATIVE
    assert v.qualitative == "POSITIVO"
    with pytest.raises(ValueParseError):
        parse_reported_value("Duvidoso", qualitative_vocabulary=vocab)


def test_meia_unidade_de_arredondamento() -> None:
    assert parse_reported_value("12,30").rounding_half_width == Decimal("0.005")
    assert parse_reported_value("7").rounding_half_width == Decimal("0.5")


@given(
    st.decimals(
        min_value=-(10**6), max_value=10**6, places=4, allow_nan=False, allow_infinity=False
    ),
    st.sampled_from([",", "."]),
)
def test_propriedade_ida_e_volta(value: Decimal, sep: str) -> None:
    text = format(value, "f").replace(".", sep)
    parsed = parse_reported_value(text)
    assert parsed.number == value
    assert parsed.decimals == max(0, -value.as_tuple().exponent)  # type: ignore[operator]
