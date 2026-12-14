"""Regras de identidade de analitos (códigos internos do laboratório).

Invariante I4: beta-hCG total (código 185) e beta-hCG livre (código 3784) são analitos
distintos. Nunca são agregados, fundidos ou substituídos automaticamente.
"""

from __future__ import annotations

BETA_HCG_TOTAL = 185
BETA_HCG_FREE = 3784

# Pares de códigos que nunca podem ser mapeados um no outro nem agregados.
PROTECTED_DISTINCT_PAIRS: frozenset[frozenset[int]] = frozenset(
    {frozenset({BETA_HCG_TOTAL, BETA_HCG_FREE})}
)


class AnalyteIdentityError(ValueError):
    pass


def assert_mapping_allowed(source_code: int, target_code: int) -> None:
    """Impede mapear/fundir um código noutro quando o par está protegido."""
    if (
        source_code != target_code
        and frozenset({source_code, target_code}) in PROTECTED_DISTINCT_PAIRS
    ):
        raise AnalyteIdentityError(
            f"Os códigos {source_code} e {target_code} são analitos distintos "
            "e não podem ser fundidos"
        )


def assert_aggregation_allowed(codes: set[int]) -> None:
    """Impede agregar num mesmo indicador analitos que devem permanecer separados."""
    for pair in PROTECTED_DISTINCT_PAIRS:
        if pair <= codes:
            a, b = sorted(pair)
            raise AnalyteIdentityError(
                f"Agregação proibida: {a} e {b} têm de ser reportados em separado"
            )
