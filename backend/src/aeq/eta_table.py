"""Leitura de uma versão da tabela de ETa% do departamento (CSV exportado).

A tabela é tratada como dado versionado: o ficheiro é identificado pelo nome e pelo SHA-256,
e cada valor guarda a fonte e a data de actualização indicadas na própria tabela.
"""

from __future__ import annotations

import csv
import hashlib
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path


@dataclass(frozen=True, slots=True)
class EtaEntry:
    code: str  # código Edeia
    name: str
    level: str  # coluna "Nivel" (significado a confirmar)
    eta_pct: Decimal
    source: str
    updated: str  # "Data Update" literal


@dataclass(frozen=True, slots=True)
class EtaChoice:
    """ETa escolhido para uma análise e porquê."""

    eta_pct: Decimal
    entries: tuple[EtaEntry, ...]
    note: str  # vazio se não houve ambiguidade


@dataclass(frozen=True, slots=True)
class EtaTable:
    file_name: str
    sha256: str
    entries: dict[str, tuple[EtaEntry, ...]]
    skipped: int  # linhas sem ETa% numérico (cut-off, vazio)

    def choose(self, code: str) -> EtaChoice | None:
        """ETa% para um código Edeia: o mais exigente se os níveis divergirem."""
        found = self.entries.get(code)
        if not found:
            return None
        values = sorted({e.eta_pct for e in found})
        note = ""
        if len(values) > 1:
            listed = ", ".join(f"nível {e.level}: {e.eta_pct}%" for e in found)
            note = f"ETa difere entre níveis ({listed}); usado o mais exigente"
        return EtaChoice(eta_pct=values[0], entries=found, note=note)


def load_eta_table(path: Path) -> EtaTable:
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig")
    entries: dict[str, list[EtaEntry]] = {}
    skipped = 0
    for row in csv.DictReader(text.splitlines()):
        code, _, name = (row.get("N Testes") or "").partition(" - ")
        code = code.strip()
        unit = (row.get("Unidades Et") or "").strip()
        literal = (row.get("Erro Total") or "").strip().replace(",", ".")
        try:
            value = Decimal(literal) if unit == "%" else None
        except InvalidOperation:
            value = None
        if not code or value is None or value <= 0:
            skipped += 1
            continue
        entries.setdefault(code, []).append(
            EtaEntry(
                code=code,
                name=name.strip(),
                level=(row.get("Nivel") or "").strip(),
                eta_pct=value,
                source=(row.get("Fonte") or "").strip(),
                updated=(row.get("Data Update") or "").strip(),
            )
        )
    return EtaTable(
        file_name=path.name,
        sha256=hashlib.sha256(raw).hexdigest(),
        entries={k: tuple(v) for k, v in entries.items()},
        skipped=skipped,
    )
