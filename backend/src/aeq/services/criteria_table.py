"""Tabela de critérios de desempenho do departamento (CSV versionado em config/).

A tabela tem uma linha por (código interno "Cod Core", código do organizador "Cod Org"): um
código interno que agrupa vários programas (ex.: E38 na ECAT) aparece em várias linhas, e pode
haver uma linha agregada inactiva ("202, 402, 417, ..."). Procurar só por "Cod Core" (como no
início) deixava a última linha ganhar — que pode ser a inactiva. Regra de procura:
  1. linhas com o mesmo código interno;
  2. dessas, as que incluem o código do organizador do programa em "Cod Org" (lista separada
     por vírgulas), preferindo as activas;
  3. se nenhuma incluir o código do organizador, usa-se a linha activa do código interno
     quando há uma só regra activa (com nota: correspondência só pelo código interno).
"""

from __future__ import annotations

import csv
import hashlib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class CriteriaTable:
    file_name: str
    sha256: str
    rows: tuple[dict[str, str], ...]

    def find(self, code: str | None, org_code: str | None) -> tuple[dict[str, str] | None, str]:
        if not code:
            return None, "programa sem código interno"
        same = [r for r in self.rows if (r.get("Cod Core") or "").strip().upper() == code.upper()]
        if not same:
            return None, "código interno sem linha na tabela"

        def active(r: dict[str, str]) -> bool:
            return (r.get("Inativo") or "").strip().lower() != "true"

        if org_code:
            tokens = org_code.strip().upper()
            hit = [
                r
                for r in same
                if tokens in {t.strip().upper() for t in (r.get("Cod Org") or "").split(",")}
            ]
            if hit:
                hit.sort(key=lambda r: not active(r))
                return hit[0], ""
        actives = [r for r in same if active(r)]
        texts = {(r.get("Criterio Falha") or "").strip() for r in actives}
        if len(texts) == 1:
            return actives[0], "correspondência só pelo código interno"
        if not actives:
            return same[-1], "só há linhas inactivas para este código interno"
        return (
            None,
            "várias regras activas para o código interno e nenhuma do código do organizador",
        )


def load_criteria_table(path: Path) -> CriteriaTable:
    raw = path.read_bytes()
    rows = tuple(csv.DictReader(raw.decode("utf-8-sig").splitlines()))
    return CriteriaTable(path.name, hashlib.sha256(raw).hexdigest(), rows)
