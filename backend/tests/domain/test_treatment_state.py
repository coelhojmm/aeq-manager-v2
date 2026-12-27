"""Estado de tratamento: função pura, uma linha por situação."""

import pytest

from aeq.domain.treatment import treatment_state


@pytest.mark.parametrize(
    ("outcome", "final", "open_status", "closed", "expected"),
    [
        ("falha", None, None, False, "por_tratar"),
        ("falha", None, "aberto", False, "em_tratamento"),
        ("falha", None, "accao_definida", True, "em_tratamento"),  # reaberta
        ("falha", None, "verificacao_eficacia", False, "aguarda_ronda"),
        ("falha", None, None, True, "tratada"),
        ("avaliacao_tecnica", None, None, False, "por_tratar"),
        ("avaliacao_tecnica", None, None, True, "por_tratar"),  # falta a decisão final
        ("avaliacao_tecnica", "aceitavel", None, False, "tratada"),
        ("avaliacao_tecnica", "nao_avaliavel", None, False, "tratada"),
        ("avaliacao_tecnica", "falha", None, False, "por_tratar"),
        ("avaliacao_tecnica", "falha", None, True, "tratada"),
        ("aceitavel", None, None, False, None),
        ("aceitavel", None, "aberto", False, "em_tratamento"),
        ("aceitavel", None, None, True, "tratada"),
        ("nao_avaliavel", None, None, False, None),
    ],
)
def test_treatment_state(
    outcome: str, final: str | None, open_status: str | None, closed: bool, expected: str | None
) -> None:
    assert treatment_state(outcome, final, open_status, closed) == expected
