"""Taxonomia de falhas AEQ em dois níveis.

Nível 1 segue o dossier (secção 2.6) e a abordagem de Kristensen & Meijer (Biochem Med 2017;
doi:10.11613/BM.2017.007). As subcategorias de nível 2 são uma PROPOSTA a validar pelo
responsável científico antes de entrarem em indicadores.

Invariante I2: causa desconhecida NÃO é falha analítica — fica INDETERMINADA.
"""

from __future__ import annotations

from enum import StrEnum


class FailureCategory(StrEnum):
    ANALYTICAL = "analítica/metodológica"
    ADMINISTRATIVE = "administrativa/processual"
    EXTERNAL = "externa ao laboratório"
    UNDETERMINED = "indeterminada"


# Proposta de nível 2 (não aprovada).
PROPOSED_SUBCATEGORIES: dict[FailureCategory, tuple[str, ...]] = {
    FailureCategory.ANALYTICAL: (
        "calibração",
        "reagente",
        "equipamento",
        "execução técnica",
        "CIQ",
    ),
    FailureCategory.ADMINISTRATIVE: (
        "transcrição",
        "unidade",
        "conversão de unidades",
        "método/grupo mal declarado",
        "não submissão (esquecimento no envio)",
        "manuseamento do material",
        "troca de amostras",
        "resultado fora do intervalo de medição reportado como valor (ex.: «0» em vez de «<1»)",
    ),
    FailureCategory.EXTERNAL: ("material do organizador", "avaliação do organizador", "transporte"),
    FailureCategory.UNDETERMINED: (),
}


def counts_as_method_failure(category: FailureCategory | None) -> bool:
    """Só falhas classificadas como analíticas contam como falha do método."""
    return category is FailureCategory.ANALYTICAL
