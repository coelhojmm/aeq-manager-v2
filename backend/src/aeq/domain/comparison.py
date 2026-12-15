"""Escolha do grupo de comparação (peer group vs todos os métodos) e métricas frente a cada um.

Regras (Plano de AEQ do departamento, 4.1 b, e decisão do responsável de 2026-12-15):
  * peer group com n ≥ 10 laboratórios → avalia-se frente ao peer group;
  * peer group com n < 10 (ou desconhecido) → avalia-se frente a «todos os métodos», por
    robustez estatística, desde que esse grupo tenha n ≥ 10;
  * o plano só admite o consenso de todos os participantes com homogeneidade entre métodos
    (CV% ≤ 10%); acima disso a escolha mantém-se mas fica ASSINALADA para revisão
    (a confirmar pelo responsável se deve bloquear a avaliação estatística);
  * nenhum grupo com n ≥ 10 → sem grupo estatisticamente válido (decide só o BIAS).

A escolha automática pode ser substituída manualmente; a substituição é registada (quem,
quando, porquê) na camada de persistência — aqui só se calcula a proposta e a justificação.

As métricas frente a «todos» são CALCULADAS pelo AEQ Manager (a Labquality publica o z só
frente ao peer group); ficam marcadas como calculadas, nunca como publicadas (I10).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum


class ComparisonGroup(StrEnum):
    PEER = "peer"
    ALL = "todos"


@dataclass(frozen=True, slots=True)
class GroupStats:
    n: int | None
    mean: Decimal | None
    sd: Decimal | None  # None se ausente ou censurado ("<0.1")
    cv_pct: Decimal | None


@dataclass(frozen=True, slots=True)
class ComparisonChoice:
    group: ComparisonGroup | None
    reason: str
    flags: tuple[str, ...] = ()


def choose_comparison(
    peer: GroupStats | None,
    all_methods: GroupStats | None,
    min_n: int = 10,
    max_cv_all: Decimal = Decimal("10"),
) -> ComparisonChoice:
    peer_n = peer.n if peer else None
    all_n = all_methods.n if all_methods else None
    if peer_n is not None and peer_n >= min_n:
        return ComparisonChoice(ComparisonGroup.PEER, f"peer group com n={peer_n} ≥ {min_n}")
    if all_n is not None and all_n >= min_n:
        flags: list[str] = []
        cv = all_methods.cv_pct if all_methods else None
        if cv is None:
            flags.append("CV% de todos os métodos desconhecido: homogeneidade não verificada")
        elif cv > max_cv_all:
            flags.append(
                f"CV% de todos os métodos = {cv}% > {max_cv_all}%: métodos pouco homogéneos "
                "(Plano 4.1 b) — rever"
            )
        peer_txt = "desconhecido" if peer_n is None else str(peer_n)
        return ComparisonChoice(
            ComparisonGroup.ALL,
            f"peer group com n={peer_txt} < {min_n}: frente a todos os métodos (n={all_n})",
            tuple(flags),
        )
    return ComparisonChoice(None, f"nenhum grupo com n ≥ {min_n}: só o BIAS pode decidir")


def bias_pct(x: Decimal | None, target: Decimal | None) -> Decimal | None:
    if x is None or target is None or target == 0:
        return None
    return Decimal(100) * (x - target) / target


def sdi(x: Decimal | None, mean: Decimal | None, sd: Decimal | None) -> Decimal | None:
    if x is None or mean is None or sd is None or sd == 0:
        return None
    return (x - mean) / sd
