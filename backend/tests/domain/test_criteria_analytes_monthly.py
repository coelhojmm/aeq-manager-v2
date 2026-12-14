from datetime import date
from decimal import Decimal as D

import pytest

from aeq.domain.analytes import (
    BETA_HCG_FREE,
    BETA_HCG_TOTAL,
    AnalyteIdentityError,
    assert_aggregation_allowed,
    assert_mapping_allowed,
)
from aeq.domain.criteria import (
    AcceptanceCriterion,
    CombineRule,
    CriterionError,
    CriterionSource,
    normalized_score,
)
from aeq.domain.monthly_report import (
    DenominatorPolicy,
    DuplicateResponseError,
    Response,
    ResponseStatus,
    compute_monthly,
)
from aeq.domain.taxonomy import FailureCategory, counts_as_method_failure

GLU = 1  # código fictício para testes
DAY = date(2026, 11, 15)


def crit(**kw: object) -> AcceptanceCriterion:
    base: dict[str, object] = dict(
        source=CriterionSource.ORGANIZER,
        analyte_code=GLU,
        unit="mmol/L",
        valid_from=date(2026, 1, 1),
    )
    base.update(kw)
    return AcceptanceCriterion(**base)  # type: ignore[arg-type]


# --- Critérios e score normalizado ---------------------------------------------------------


def test_score_com_sinal() -> None:
    c = crit(percent=D("10"))
    s = normalized_score(D("4.5"), D("5.0"), c, on=DAY, unit="mmol/L")
    assert s.value == D("-1") and s.within is True
    s2 = normalized_score(D("5.6"), D("5.0"), c, on=DAY, unit="mmol/L")
    assert s2.value == D("1.2") and s2.within is False


def test_regra_o_maior_estilo_clia() -> None:
    c = crit(percent=D("8"), absolute=D("0.33"), combine=CombineRule.GREATER_OF)
    assert c.allowable_limit(D("3.0")) == D("0.33")  # 8 % de 3,0 = 0,24 < 0,33
    assert c.allowable_limit(D("10.0")) == D("0.800")


def test_unidade_diferente_e_recusada() -> None:
    s = normalized_score(D("90"), D("100"), crit(percent=D("10")), on=DAY, unit="mg/dL")
    assert s.value is None and "Unidade" in (s.reason or "")


def test_fora_de_vigencia() -> None:
    c = crit(percent=D("10"), valid_to=date(2026, 6, 30))
    assert normalized_score(D("1"), D("1"), c, on=DAY, unit="mmol/L").value is None


def test_criterio_interno_exige_aprovacao() -> None:
    c = crit(source=CriterionSource.BIOLOGICAL_VARIATION, percent=D("6.9"))
    assert normalized_score(D("1"), D("1"), c, on=DAY, unit="mmol/L").value is None
    c_ok = crit(source=CriterionSource.BIOLOGICAL_VARIATION, percent=D("6.9"), approved=True)
    assert normalized_score(D("1"), D("1"), c_ok, on=DAY, unit="mmol/L").value == D("0")


@pytest.mark.parametrize(
    "kw",
    [
        {},
        {"percent": D("0")},
        {"percent": D("5"), "absolute": D("1")},
        {"percent": D("5"), "combine": CombineRule.GREATER_OF},
    ],
)
def test_criterios_invalidos(kw: dict[str, object]) -> None:
    with pytest.raises(CriterionError):
        crit(**kw)


# --- beta-hCG 185 vs 3784 -----------------------------------------------------------------


def test_beta_hcg_nunca_fundidos() -> None:
    with pytest.raises(AnalyteIdentityError):
        assert_mapping_allowed(BETA_HCG_FREE, BETA_HCG_TOTAL)
    with pytest.raises(AnalyteIdentityError):
        assert_mapping_allowed(BETA_HCG_TOTAL, BETA_HCG_FREE)
    with pytest.raises(AnalyteIdentityError):
        assert_aggregation_allowed({BETA_HCG_TOTAL, BETA_HCG_FREE, 1})
    assert_mapping_allowed(BETA_HCG_TOTAL, BETA_HCG_TOTAL)


# --- Taxonomia ----------------------------------------------------------------------------


def test_indeterminada_nao_e_analitica() -> None:
    assert not counts_as_method_failure(FailureCategory.UNDETERMINED)
    assert not counts_as_method_failure(None)
    assert counts_as_method_failure(FailureCategory.ANALYTICAL)


# --- Relatório mensal ---------------------------------------------------------------------

POLICY = DenominatorPolicy(include_educational=False, include_not_evaluated=False)


def r(
    key: str,
    status: ResponseStatus,
    failed: bool = False,
    cat: FailureCategory | None = None,
    assay: str = "A",
) -> Response:
    return Response(key, GLU, assay, status, failed, cat)


def test_nao_submissoes_fora_do_denominador() -> None:
    m = compute_monthly(
        [
            r("1", ResponseStatus.SUBMITTED_EVALUATED, True, FailureCategory.ANALYTICAL, "A"),
            r("2", ResponseStatus.SUBMITTED_EVALUATED, True, FailureCategory.ADMINISTRATIVE, "A"),
            r("3", ResponseStatus.SUBMITTED_EVALUATED, True, FailureCategory.UNDETERMINED, "B"),
            r("4", ResponseStatus.SUBMITTED_EVALUATED),
            r("5", ResponseStatus.NOT_SUBMITTED),
            r("6", ResponseStatus.EDUCATIONAL, True, FailureCategory.ANALYTICAL),
        ],
        POLICY,
    )
    assert m.responses_handled == 4
    assert m.method_failures == 1
    assert m.administrative_failures == 1
    assert m.undetermined_failures == 1
    assert m.assays_with_failures == 2
    assert m.method_failure_rate_pct == D(25)
    assert m.not_submitted == 1


def test_denominador_zero_nao_aplicavel() -> None:
    m = compute_monthly([r("1", ResponseStatus.NOT_SUBMITTED)], POLICY)
    assert m.method_failure_rate_pct is None


def test_grao_duplicado_e_recusado() -> None:
    with pytest.raises(DuplicateResponseError):
        compute_monthly([r("1", ResponseStatus.SUBMITTED_EVALUATED)] * 2, POLICY)


def test_politica_educativos_e_explicita() -> None:
    rows = [r("1", ResponseStatus.EDUCATIONAL), r("2", ResponseStatus.SUBMITTED_EVALUATED)]
    assert compute_monthly(rows, POLICY).responses_handled == 1
    incl = DenominatorPolicy(include_educational=True, include_not_evaluated=False)
    assert compute_monthly(rows, incl).responses_handled == 2
