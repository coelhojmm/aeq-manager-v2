"""Estado de tratamento de um resultado (27/12/2026).

A decisão do critério («Falha») é um facto e não muda por ser comentada. O que muda é o que falta
fazer. Este estado é a única fonte para todos os ecrãs:

* ``por_tratar``    falha sem tratamento, ou avaliação técnica sem decisão final;
* ``em_tratamento`` há um caso aberto;
* ``aguarda_ronda`` há um caso aberto à espera da ronda seguinte para confirmar;
* ``tratada``       caso fechado, ou decisão final que não é falha;
* ``None``          nada a tratar (ex.: aceitável, com ou sem comentários).

Um comentário, só por si, não dá uma falha por tratada: falta a causa e a conclusão.
"""

from __future__ import annotations

WAITING_STATUS = "verificacao_eficacia"


def treatment_state(
    outcome: str,
    final_outcome: str | None,
    open_case_status: str | None,
    has_closed_case: bool,
) -> str | None:
    if open_case_status is not None:
        return "aguarda_ronda" if open_case_status == WAITING_STATUS else "em_tratamento"
    if outcome == "avaliacao_tecnica" and final_outcome is None:
        return "por_tratar"  # um caso fechado não substitui a decisão final
    effective = final_outcome if outcome == "avaliacao_tecnica" else outcome
    if has_closed_case:
        return "tratada"
    if effective == "falha":
        return "por_tratar"
    return "tratada" if outcome == "avaliacao_tecnica" else None
