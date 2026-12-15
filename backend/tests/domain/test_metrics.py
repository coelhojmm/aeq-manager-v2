from decimal import Decimal as D

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aeq.domain.metrics import (
    MetricId,
    ReconciliationStatus,
    compute,
    compute_from_reported,
    reconcile,
    u_x_is_negligible,
)
from aeq.domain.values import parse_reported_value as pv


def test_d_percent_preserva_sinal() -> None:
    assert compute(MetricId.PERCENT_DIFFERENCE, x=D("95"), X=D("100")).value == D("-5")
    assert compute(MetricId.PERCENT_DIFFERENCE, x=D("105"), X=D("100")).value == D("5")


def test_z_preserva_sinal() -> None:
    assert compute(MetricId.Z_SCORE, x=D("4.2"), X=D("5.0"), sigma_pt=D("0.4")).value == D("-2")


def test_z_prime_menor_que_z_em_modulo() -> None:
    z = compute(MetricId.Z_SCORE, x=D("6"), X=D("5"), sigma_pt=D("0.4")).value
    zp = compute(MetricId.Z_PRIME, x=D("6"), X=D("5"), sigma_pt=D("0.4"), u_X=D("0.3")).value
    assert z is not None and zp is not None
    assert zp == D("2")  # 1/sqrt(0.16+0.09) = 1/0.5
    assert abs(zp) < abs(z)


def test_en_e_zeta() -> None:
    assert compute(MetricId.EN, x=D("10.3"), X=D("10"), U_x=D("0.3"), U_X=D("0.4")).value == D(
        "0.6"
    )
    assert compute(MetricId.ZETA, x=D("9.7"), X=D("10"), u_x=D("0.3"), u_X=D("0.4")).value == D(
        "-0.6"
    )


def test_sdi_distinto_de_z() -> None:
    r = compute(MetricId.SDI, x=D("5.5"), peer_mean=D("5.0"), peer_sd=D("0.25"))
    assert r.value == D("2")
    # passar sigma_pt ao SDI é recusado: as definições não se misturam
    bad = compute(MetricId.SDI, x=D("5.5"), peer_mean=D("5.0"), sigma_pt=D("0.25"))
    assert bad.value is None and bad.reason


@pytest.mark.parametrize(
    ("metric", "inputs", "fragment"),
    [
        (MetricId.PERCENT_DIFFERENCE, {"x": D("1"), "X": D("0")}, "X = 0"),
        (MetricId.Z_SCORE, {"x": D("1"), "X": D("1"), "sigma_pt": D("0")}, "> 0"),
        (MetricId.Z_SCORE, {"x": D("1"), "X": D("1"), "sigma_pt": None}, "sigma_pt"),
        (MetricId.ZETA, {"x": D("1"), "X": D("1"), "u_x": D("0"), "u_X": D("0")}, "nulo"),
    ],
)
def test_nao_calcula_sem_elementos_validos(
    metric: MetricId, inputs: dict[str, D | None], fragment: str
) -> None:
    r = compute(metric, **inputs)
    assert r.value is None
    assert r.reason is not None and fragment in r.reason


def test_censurado_nao_tem_metrica() -> None:
    r = compute_from_reported(MetricId.PERCENT_DIFFERENCE, x=pv("<0,5"), X=pv("0,80"))
    assert r.value is None
    assert "censurado" in (r.reason or "")


def test_ausente_nao_e_zero() -> None:
    r = compute_from_reported(MetricId.PERCENT_DIFFERENCE, x=pv(""), X=pv("0,80"))
    assert r.value is None


def test_criterio_iso_u_x_desprezavel() -> None:
    assert u_x_is_negligible(D("0.1"), D("0.4"))
    assert not u_x_is_negligible(D("0.12"), D("0.4"))


# --- Reconciliação -------------------------------------------------------------------------


def test_reconciliacao_coerente_com_arredondamento() -> None:
    # x=4,21 ; X=4,00 ; D% exacto = 5,25 ; organizador publica 5,3 (1 casa)
    r = reconcile(MetricId.PERCENT_DIFFERENCE, pv("5,3"), x=pv("4,21"), X=pv("4,00"))
    assert r.status is ReconciliationStatus.CONSISTENT


def test_reconciliacao_detecta_sinal_trocado() -> None:
    r = reconcile(MetricId.PERCENT_DIFFERENCE, pv("-5,3"), x=pv("4,21"), X=pv("4,00"))
    assert r.status is ReconciliationStatus.INCONSISTENT


def test_reconciliacao_detecta_z_com_sd_errado() -> None:
    # z publicado 2,0 mas com σpt=0,20 o z é 1,0
    r = reconcile(MetricId.Z_SCORE, pv("2,0"), x=pv("5,20"), X=pv("5,00"), sigma_pt=pv("0,20"))
    assert r.status is ReconciliationStatus.INCONSISTENT


def test_reconciliacao_nao_verificavel_com_censurado() -> None:
    r = reconcile(MetricId.PERCENT_DIFFERENCE, pv("5"), x=pv("<4"), X=pv("4,00"))
    assert r.status is ReconciliationStatus.NOT_VERIFIABLE


@given(
    x=st.decimals(min_value=1, max_value=1000, places=2),
    X=st.decimals(min_value=1, max_value=1000, places=2),
    decimals=st.integers(min_value=0, max_value=3),
)
def test_propriedade_d_percent_arredondado_e_sempre_coerente(x: D, X: D, decimals: int) -> None:
    exact = compute(MetricId.PERCENT_DIFFERENCE, x=x, X=X).value
    assert exact is not None
    published = exact.quantize(D(1).scaleb(-decimals))
    text = format(published, "f").replace(".", ",")
    r = reconcile(MetricId.PERCENT_DIFFERENCE, pv(text), x=pv(format(x, "f")), X=pv(format(X, "f")))
    assert r.status is ReconciliationStatus.CONSISTENT


@given(
    x=st.decimals(min_value=-50, max_value=50, places=2),
    X=st.decimals(min_value=-50, max_value=50, places=2),
    s=st.decimals(min_value=D("0.01"), max_value=10, places=2),
)
def test_propriedade_sinal_de_z_igual_ao_de_x_menos_X(x: D, X: D, s: D) -> None:
    z = compute(MetricId.Z_SCORE, x=x, X=X, sigma_pt=s).value
    assert z is not None
    assert (z > 0) == (x > X) and (z < 0) == (x < X)


# --- SD censurado ("<0.1"): verificação unilateral ------------------------------------------


def test_sd_censurado_permite_verificacao_parcial() -> None:
    # β2M 25/3 S001: alvo 1.7, resultado 1.9, SD "<0.1", z publicado 2.15.
    # Com 0 < SD ≤ 0,1 o z tem de ser ≥ (1.85 − 1.75)/0.1 = 1 ⇒ 2.15 é compatível.
    r = reconcile(MetricId.SDI, pv("2.15"), x=pv("1.9"), peer_mean=pv("1.7"), peer_sd=pv("<0.1"))
    assert r.status is ReconciliationStatus.PARTIAL


def test_sd_censurado_detecta_sinal_trocado() -> None:
    r = reconcile(MetricId.SDI, pv("-2.15"), x=pv("1.9"), peer_mean=pv("1.7"), peer_sd=pv("<0.1"))
    assert r.status is ReconciliationStatus.INCONSISTENT


def test_sd_censurado_detecta_z_demasiado_pequeno() -> None:
    # diferença mínima 0,10 com SD ≤ 0,1 ⇒ z ≥ 1; um z publicado de 0,20 é impossível
    r = reconcile(MetricId.SDI, pv("0.20"), x=pv("1.9"), peer_mean=pv("1.7"), peer_sd=pv("<0.1"))
    assert r.status is ReconciliationStatus.INCONSISTENT


def test_sd_censurado_nao_se_aplica_ao_d_percent_nem_a_resultados() -> None:
    r = reconcile(MetricId.PERCENT_DIFFERENCE, pv("5"), x=pv("<4"), X=pv("4.00"))
    assert r.status is ReconciliationStatus.NOT_VERIFIABLE
