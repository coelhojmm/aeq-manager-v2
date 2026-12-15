from decimal import Decimal as D

from aeq.domain.comparison import (
    ComparisonGroup,
    GroupStats,
    bias_pct,
    choose_comparison,
    sdi,
)


def g(n: int | None, cv: str | None = "5") -> GroupStats:
    return GroupStats(n=n, mean=D("10"), sd=D("1"), cv_pct=None if cv is None else D(cv))


def test_peer_grande_usa_peer() -> None:
    c = choose_comparison(g(25), g(90))
    assert c.group is ComparisonGroup.PEER and not c.flags


def test_peer_pequeno_usa_todos() -> None:
    c = choose_comparison(g(7), g(31))
    assert c.group is ComparisonGroup.ALL and "n=7" in c.reason and not c.flags


def test_peer_pequeno_todos_heterogeneo_fica_assinalado() -> None:
    c = choose_comparison(g(7), g(135, cv="24.5"))
    assert c.group is ComparisonGroup.ALL
    assert c.flags and "pouco homogéneos" in c.flags[0]


def test_nenhum_grupo_valido() -> None:
    assert choose_comparison(g(3), g(8)).group is None
    assert choose_comparison(None, None).group is None


def test_limite_exacto_de_10() -> None:
    assert choose_comparison(g(10), g(50)).group is ComparisonGroup.PEER


def test_metricas_calculadas() -> None:
    assert bias_pct(D("11"), D("10")) == D("10")
    assert sdi(D("12"), D("10"), D("0.5")) == D("4")
    assert sdi(D("12"), D("10"), None) is None  # SD censurado: não se inventa
    assert bias_pct(D("1"), D("0")) is None
