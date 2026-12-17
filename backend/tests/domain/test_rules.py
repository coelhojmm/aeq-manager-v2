from decimal import Decimal as D

import pytest

from aeq.domain.rules import (
    BiasSdiRule,
    Outcome,
    TargetTraceability,
    censored_interval,
    evaluate_censored,
    parse_bias_sdi_rule,
)

TEXT = "VARSR: BIAS > ETa; ANC e/ou VANRSR: BIAS > ETa e ID / SDI > 3,0 (p < 0,01)."
CONS = TargetTraceability.CONSENSUS
REF = TargetTraceability.REFERENCE


def test_parse_limites() -> None:
    rule = parse_bias_sdi_rule(TEXT)
    assert rule is not None and rule.sdi_limit == D("3.0")
    r2 = parse_bias_sdi_rule(
        "VARSR: BIAS > ETa; ANC e/ou VANRSR: BIAS > ETa e ID / SDI > 2,0 (p<0,05)"
    )
    assert r2 is not None and r2.sdi_limit == D("2.0")
    assert parse_bias_sdi_rule("Critérios qualitativos (para o cutoff adoptado)") is None


def test_consenso_sdi_dentro_do_limite_e_aceitavel_mesmo_sem_eta() -> None:
    rule = BiasSdiRule(sdi_limit=D("3.0"))
    outcome, _ = rule.evaluate(D("-4.62"), D("-2.47"), CONS, 20)
    assert outcome is Outcome.ACCEPTABLE


def test_consenso_sdi_acima_sem_eta_fica_pendente() -> None:
    outcome, _ = BiasSdiRule(sdi_limit=D("3.0")).evaluate(D("-12"), D("-3.4"), CONS, 20)
    assert outcome is Outcome.PENDING_ETA


@pytest.mark.parametrize(
    ("bias", "sdi", "expected"),
    [
        (D("-12"), D("-3.4"), Outcome.METHOD_FAILURE),  # ambas as condições, sinal negativo
        (D("12"), D("3.4"), Outcome.METHOD_FAILURE),
        (D("-8"), D("-3.4"), Outcome.ACCEPTABLE),  # BIAS dentro do ETa
        (D("-12"), D("-2.9"), Outcome.ACCEPTABLE),  # SDI dentro do limite
    ],
)
def test_consenso_exige_as_duas_condicoes(bias: D, sdi: D, expected: Outcome) -> None:
    outcome, _ = BiasSdiRule(sdi_limit=D("3.0"), eta_pct=D("10")).evaluate(bias, sdi, CONS, 20)
    assert outcome is expected


def test_referencia_so_bias() -> None:
    rule = BiasSdiRule(sdi_limit=D("3.0"), eta_pct=D("10"))
    assert rule.evaluate(D("-11"), D("-0.5"), REF)[0] is Outcome.METHOD_FAILURE
    assert rule.evaluate(D("9"), D("5"), REF)[0] is Outcome.ACCEPTABLE


def test_sem_sdi_e_sem_eta_nao_e_avaliavel() -> None:
    outcome, _ = BiasSdiRule(sdi_limit=D("3.0")).evaluate(D("-9.5"), None, CONS, 20)
    assert outcome is Outcome.NOT_ASSESSABLE


def test_sem_sdi_mas_bias_dentro_do_eta_e_aceitavel() -> None:
    outcome, _ = BiasSdiRule(sdi_limit=D("3.0"), eta_pct=D("10")).evaluate(
        D("-9.5"), None, CONS, 20
    )
    assert outcome is Outcome.ACCEPTABLE


def test_limite_exacto_nao_e_falha() -> None:
    # "> 3,0": |SDI| = 3,0 não ultrapassa o limite
    outcome, _ = BiasSdiRule(sdi_limit=D("3.0"), eta_pct=D("5")).evaluate(
        D("-20"), D("-3.0"), CONS, 20
    )
    assert outcome is Outcome.ACCEPTABLE


# Plano de AEQ 4.1 b): critério duplo só com grupo de comparação ≥ 10 laboratórios.
@pytest.mark.parametrize(
    ("bias", "sdi", "n", "expected"),
    [
        (D("4"), D("0.5"), 5, Outcome.ACCEPTABLE),  # |BIAS| ≤ ETa basta
        (D("12"), D("0.5"), 5, Outcome.TECHNICAL_REVIEW),  # SDI pequeno não absolve
        (D("12"), D("5"), 5, Outcome.TECHNICAL_REVIEW),  # SDI grande também não condena
        (D("12"), D("0.5"), None, Outcome.TECHNICAL_REVIEW),  # n desconhecido = não válido
        (None, None, 3, Outcome.NOT_ASSESSABLE),
        (D("12"), D("5"), 10, Outcome.METHOD_FAILURE),  # n = 10 já é válido
    ],
)
def test_consenso_grupo_pequeno(
    bias: D | None, sdi: D | None, n: int | None, expected: Outcome
) -> None:
    rule = BiasSdiRule(sdi_limit=D("3.0"), eta_pct=D("10"))
    assert rule.evaluate(bias, sdi, CONS, n)[0] is expected


def test_consenso_grupo_pequeno_sem_eta_fica_pendente() -> None:
    outcome, _ = BiasSdiRule(sdi_limit=D("3.0")).evaluate(D("12"), D("0.5"), CONS, 4)
    assert outcome is Outcome.PENDING_ETA


def test_referencia_ignora_n_do_grupo() -> None:
    rule = BiasSdiRule(sdi_limit=D("3.0"), eta_pct=D("10"))
    assert rule.evaluate(D("12"), D("0.1"), REF, 2)[0] is Outcome.METHOD_FAILURE


# --- Resultados censurados ------------------------------------------------------------------

_R = BiasSdiRule(sdi_limit=D("3"), eta_pct=D("20"))
_C = TargetTraceability.CONSENSUS


def test_censored_interval() -> None:
    assert censored_interval("<", D("0.5")) == (D(0), D("0.5"))
    lo, hi = censored_interval("≥", D(5))
    assert lo == 5 and hi > 10**9


def test_censurado_muito_abaixo_do_alvo_e_falha_em_todo_o_intervalo() -> None:
    # "<0,5" com alvo 20 e SD 1: no melhor caso BIAS −97,5% e SDI −19,5 → falha
    out, why, b, s = evaluate_censored(_R, "<", D("0.5"), D(20), D(1), _C, 30)
    assert out is Outcome.METHOD_FAILURE
    assert b is not None and b < 0 and s is not None and s < 0  # sinal preservado
    assert "censurado" in why


def test_censurado_compativel_com_o_alvo_nao_e_avaliavel() -> None:
    out, _, b, _ = evaluate_censored(_R, "<", D(25), D(20), D(1), _C, 30)
    assert out is Outcome.NOT_ASSESSABLE and b is None


def test_censurado_perto_do_alvo_depende_do_valor_real() -> None:
    # "<19" com alvo 20: melhor caso BIAS −5% (aceitável), pior −100% (falha) → não conclui
    out, why, _, _ = evaluate_censored(_R, "<", D(19), D(20), D(1), _C, 30)
    assert out is Outcome.NOT_ASSESSABLE
    assert "depende do valor real" in why


def test_censurado_superior_acima_do_alvo() -> None:
    out, _, _, _ = evaluate_censored(_R, ">", D(100), D(20), D(2), _C, 30)
    assert out is Outcome.METHOD_FAILURE


def test_censurado_sem_alvo() -> None:
    out, _, _, _ = evaluate_censored(_R, "<", D(1), None, None, _C, 30)
    assert out is Outcome.NOT_ASSESSABLE
