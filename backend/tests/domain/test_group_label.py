"""Nome do grupo «todos» no relatório mensal: sem o texto do PDF que o extractor lhe junta."""

import pytest

from aeq.services.month_report import _group_stats


@pytest.mark.parametrize(
    ("literal", "shown"),
    [
        ("All methods Report info Participants 27 participants from", "All methods"),
        ("All methods method. where results deviating", "All methods"),
        ("All methods Copyright © Labquality Oy 05.04.2025", "All methods"),
        ("Biotech Trinity", "Biotech Trinity"),
        (None, None),
    ],
)
def test_nome_do_grupo_sem_ruido(literal: str | None, shown: str | None) -> None:
    assert _group_stats({"all": {"label": literal}}, "all")["grupo"] == shown
