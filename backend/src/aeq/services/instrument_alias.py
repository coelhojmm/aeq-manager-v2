"""Correcções do equipamento/método DECLARADO nos relatórios do organizador.

Alguns relatórios trazem um equipamento errado porque o registo do laboratório no organizador
está desactualizado. Exemplo: «e602» na cTnI do L13 e no hCG livre e HE4 do L15. O e602 saiu de
serviço em 08/04/2024 e o real é o e801 (decisões de José Coelho, 17/12 e 19/12/2026).

Regras:
- o RAW guarda SEMPRE o literal do relatório, e esta correcção nunca o altera;
- a correcção só muda o que se MOSTRA (modelo declarado), com a nota e quem decidiu;
- a tabela é versionada em config/equipamentos/equipamento_relatorio_alias.csv.

O equipamento concreto (CRL-…) continua a vir da resolução pelo n.º de série (importer) ou, no
futuro, da tabela analito × módulo.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from aeq.services.catalog import CONFIG_DIR

ALIAS_FILE = CONFIG_DIR / "equipamentos" / "equipamento_relatorio_alias.csv"


@dataclass(frozen=True)
class Alias:
    real_model: str
    note: str
    decided_by: str
    decided_on: str


def _key(*parts: str | None) -> tuple[str, ...]:
    return tuple((p or "").strip().casefold() for p in parts)


@lru_cache(maxsize=4)
def load(path: Path = ALIAS_FILE) -> dict[tuple[str, ...], Alias]:
    """(organizador, programa, analito do relatório, equipamento do relatório) → Alias."""
    if not path.exists():
        return {}
    out: dict[tuple[str, ...], Alias] = {}
    with path.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            out[
                _key(
                    row["organizador"],
                    row["programa"],
                    row["analito_relatorio"],
                    row["equipamento_relatorio"],
                )
            ] = Alias(
                row["modelo_real"].strip(), row["nota"].strip(), row["decidido_por"], row["data"]
            )
    return out


def declared(
    provider: str | None,
    scheme: str | None,
    provider_analyte: str | None,
    reported: str | None,
    *,
    path: Path = ALIAS_FILE,
) -> tuple[str | None, Alias | None]:
    """Modelo a mostrar para o equipamento declarado no relatório, e a correcção aplicada (se
    houver). Sem correcção devolve o próprio literal."""
    if not reported:
        return None, None
    alias = load(path).get(_key(provider, scheme, provider_analyte, reported))
    return (alias.real_model, alias) if alias else (reported, None)
