"""Equipamentos a partir da aplicação de gestão de equipamentos do CORE (exportação CSV).

Decisão de 16/12/2026: o CSV é a fonte da IDENTIDADE dos equipamentos e das DATAS DE
SERVIÇO; o Plano de Acompanhamento (equipment.py) fica com LCIN, imobilizado, OBS e o plano
de manutenção/calibração.

Identidade = (Nr. LAB, n.º de série normalizado). O Nr. LAB é uma posição que se reutiliza
quando um equipamento é substituído (CRL-302: e602 até 08/04/2024, e801 desde 20/03/2024).
Datas sobrepostas no mesmo número são aceites com aviso (uso em paralelo, confirmado por
J. Coelho para o CRL-302); um resultado de AEQ nesse intervalo é atribuído manualmente.

Colunas esperadas: N Areas, N Fornecedor, Equipamento, Numero, Modulo, Designacao, Nserie,
Robotica, Inicio Servico, Obsoleto, Fim Servico. Linhas "Manual" com Numero 999 e n.º de série
"default" não são equipamentos e são ignoradas.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import date
from itertools import pairwise
from pathlib import Path
from typing import Any

import psycopg

from aeq.services.core_catalog import CatalogError
from aeq.services.equipment import audit, deactivate, history, lab_number, new_load, serial_key

COLUMNS = (
    "N Areas",
    "N Fornecedor",
    "Equipamento",
    "Numero",
    "Modulo",
    "Designacao",
    "Nserie",
    "Robotica",
    "Inicio Servico",
    "Obsoleto",
    "Fim Servico",
)
# Campos que o CSV gere (por esta ordem no histórico).
FIELDS = (
    "area",
    "brand",
    "model",
    "line_name",
    "designation",
    "serial_number",
    "robotics",
    "service_start",
    "service_end",
    "obsolete",
)
Key = tuple[str, str | None]


@dataclass(frozen=True, slots=True)
class RegistryItem:
    internal_number: str
    serial_number: str | None
    area: str | None
    brand: str | None
    model: str
    line_name: str | None
    designation: str | None
    robotics: bool | None
    service_start: date | None
    service_end: date | None
    obsolete: bool

    @property
    def key(self) -> Key:
        return (self.internal_number, serial_key(self.serial_number))

    def value(self, f: str) -> str | None:
        v = getattr(self, f)
        if v is None:
            return None
        if isinstance(v, bool):
            return "true" if v else "false"
        return v.isoformat() if isinstance(v, date) else str(v)


@dataclass(slots=True)
class RegistryPlan:
    rows: int
    warnings: list[str]
    new: list[RegistryItem] = field(default_factory=list)
    changed: dict[Key, list[tuple[str, str | None, str | None]]] = field(default_factory=dict)
    deactivate: list[Key] = field(default_factory=list)
    reactivate: list[Key] = field(default_factory=list)
    adopt: list[Key] = field(default_factory=list)  # equipamento criado pelo Plano → CSV
    incoming: dict[Key, RegistryItem] = field(default_factory=dict)
    ids: dict[Key, int] = field(default_factory=dict)

    @property
    def empty(self) -> bool:
        return not (self.new or self.changed or self.deactivate or self.reactivate)


def _s(v: str | None) -> str | None:
    s = " ".join((v or "").split())
    return s or None


def _d(v: str | None, where: str, col: str) -> date | None:
    s = _s(v)
    if s is None:
        return None
    try:
        return date.fromisoformat(s)
    except ValueError as exc:
        raise CatalogError(f"{where}: data inválida em {col!r}: {s!r}") from exc


def _b(v: str | None) -> bool | None:
    s = (_s(v) or "").lower()
    if s in ("1", "true", "sim", "verdadeiro"):
        return True
    if s in ("0", "false", "não", "nao", "falso"):
        return False
    return None


CORRECTIONS = (
    Path(__file__).resolve().parents[4] / "config" / "equipamentos" / "correcoes_numero.csv"
)


def load_number_corrections(path: Path = CORRECTIONS) -> dict[tuple[str, str | None], str]:
    """(número no CSV, n.º de série normalizado) → Nr. LAB correcto.

    Correcções confirmadas pelo responsável, aplicadas na leitura do CSV enquanto a fonte não
    for corrigida (ex.: 16/12/2026 — e801 18U0-04 está no CSV como 306; o correcto é CRL-307).
    """
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as fh:
        return {
            (lab_number("CRL", r["numero_csv"]), serial_key(r["nserie"])): r["nr_lab_correcto"]
            for r in csv.DictReader(fh, delimiter=";")
        }


def read_registry_csv(
    path: Path, corrections: dict[tuple[str, str | None], str] | None = None
) -> tuple[list[RegistryItem], list[str]]:
    fixes = load_number_corrections() if corrections is None else corrections
    with path.open(encoding="utf-8-sig", newline="") as fh:
        sample = fh.read(4096)
        fh.seek(0)
        dialect = csv.Sniffer().sniff(sample, delimiters=",;")
        reader = csv.DictReader(fh, dialect=dialect)
        missing = [c for c in COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise CatalogError(f"Faltam colunas: {', '.join(missing)}")
        rows = list(reader)
    items: list[RegistryItem] = []
    warnings: list[str] = []
    seen: dict[Key, int] = {}
    for n, r in enumerate(rows, start=2):
        where = f"Linha {n}"
        num, ns = _s(r["Numero"]), _s(r["Nserie"])
        if num == "999" or (ns or "").lower() == "default":
            continue  # marcadores de execução manual, não são equipamentos
        if not num or not num.isdigit():
            raise CatalogError(f"{where}: Numero inválido: {num!r}")
        model = _s(r["Equipamento"])
        if not model:
            raise CatalogError(f"{where}: sem Equipamento")
        start, end = (
            _d(r["Inicio Servico"], where, "Inicio Servico"),
            _d(r["Fim Servico"], where, "Fim Servico"),
        )
        if start and end and end < start:
            raise CatalogError(f"{where}: fim de serviço anterior ao início")
        nr = lab_number("CRL", num)
        fixed = fixes.get((nr, serial_key(ns)))
        if fixed:
            warnings.append(
                f"{nr} {model} {ns}: Nr. LAB corrigido para {fixed} (correcção confirmada)"
            )
            nr = fixed
        item = RegistryItem(
            internal_number=nr,
            serial_number=ns,
            area=_s(r["N Areas"]),
            brand=_s(r["N Fornecedor"]),
            model=model,
            line_name=_s(r["Modulo"]),
            designation=_s(r["Designacao"]),
            robotics=_b(r["Robotica"]),
            service_start=start,
            service_end=end,
            obsolete=bool(_b(r["Obsoleto"])),
        )
        if item.key in seen:
            raise CatalogError(
                f"{where}: {item.internal_number} / {ns} repetido (linha {seen[item.key]})"
            )
        seen[item.key] = n
        tag = f"{item.internal_number} {model} {ns or ''}".strip()
        if item.obsolete and not end:
            warnings.append(f"{tag}: obsoleto sem fim de serviço")
        if end and not item.obsolete:
            warnings.append(f"{tag}: fim de serviço {end} mas não marcado obsoleto")
        if not start:
            warnings.append(f"{tag}: sem início de serviço")
        items.append(item)
    # sobreposições no mesmo número
    by_nr: dict[str, list[RegistryItem]] = {}
    for it in items:
        by_nr.setdefault(it.internal_number, []).append(it)
    for nr, lst in by_nr.items():
        lst.sort(key=lambda i: i.service_start or date.min)
        for a, b in pairwise(lst):
            if b.service_start and (a.service_end is None or a.service_end > b.service_start):
                warnings.append(
                    f"{nr}: sobreposição — {a.model} {a.serial_number} até "
                    f"{a.service_end or '…'}; {b.model} {b.serial_number} desde "
                    f"{b.service_start} (resultados nesse intervalo: atribuição manual)"
                )
    if not items:
        raise CatalogError("O CSV não tem equipamentos")
    return items, warnings


_SELECT = (
    "SELECT id, internal_number, serial_number, area, brand, model, line_name, designation, "
    "robotics, service_start, service_end, obsolete, active, source FROM aeq.instrument "
    "WHERE deleted_at IS NULL"
)


def plan_registry_load(
    conn: psycopg.Connection[Any], items: list[RegistryItem], warnings: list[str]
) -> RegistryPlan:
    plan = RegistryPlan(
        rows=len(items), warnings=list(warnings), incoming={i.key: i for i in items}
    )
    current: dict[Key, tuple[RegistryItem, bool, str]] = {}
    for r in conn.execute(_SELECT).fetchall():
        it = RegistryItem(
            r[1], r[2], r[3], r[4], r[5] or "", r[6], r[7], r[8], r[9], r[10], bool(r[11])
        )
        current[it.key] = (it, bool(r[12]), str(r[13]))
        plan.ids[it.key] = int(r[0])
    for it in items:
        old = current.get(it.key)
        if old is None:
            plan.new.append(it)
            continue
        prev, active, source = old
        diffs = [(f, prev.value(f), it.value(f)) for f in FIELDS if prev.value(f) != it.value(f)]
        if source != "csv":
            plan.adopt.append(it.key)
            diffs.append(("source", source, "csv"))
        if diffs:
            plan.changed[it.key] = diffs
        if not active:
            plan.reactivate.append(it.key)
    plan.deactivate = sorted(
        (
            k
            for k, (_, active, src) in current.items()
            if active and src == "csv" and k not in plan.incoming
        ),
        key=lambda k: (k[0], k[1] or ""),
    )
    return plan


def apply_registry_load(
    conn: psycopg.Connection[Any],
    plan: RegistryPlan,
    *,
    file_name: str,
    sha256: str,
    actor: str,
    note: str | None = None,
) -> int:
    if plan.empty:
        raise CatalogError("Sem diferenças face ao registo actual: nada a carregar")
    cols = ", ".join(FIELDS)
    with conn.transaction():
        load_id = new_load(conn, "equipment_registry", plan, file_name, sha256, actor, note)
        for it in plan.new:
            r = conn.execute(
                f"INSERT INTO aeq.instrument (internal_number, serial_key, {cols}, source, "
                "created_load_id, updated_load_id) VALUES (%s, %s, "
                + ", ".join(["%s"] * len(FIELDS))
                + ", 'csv', %s, %s) RETURNING id",
                [
                    it.internal_number,
                    it.key[1],
                    *(getattr(it, f) for f in FIELDS),
                    load_id,
                    load_id,
                ],
            ).fetchone()
            assert r is not None
            history(conn, int(r[0]), load_id, "*", None, "criado")
        for k in sorted(set(plan.changed) | set(plan.reactivate), key=lambda k: (k[0], k[1] or "")):
            it, iid = plan.incoming[k], plan.ids[k]
            for f, old, new in plan.changed.get(k, []):
                history(conn, iid, load_id, f, old, new)
            if k in plan.reactivate:
                history(conn, iid, load_id, "active", "false", "true")
            sets = ", ".join(f"{f}=%s" for f in FIELDS)
            conn.execute(
                f"UPDATE aeq.instrument SET {sets}, source='csv', active=true, "
                "updated_at=now(), updated_load_id=%s WHERE id=%s",
                [*(getattr(it, f) for f in FIELDS), load_id, iid],
            )
        for k in plan.deactivate:
            deactivate(conn, plan.ids[k], load_id)
        audit(conn, actor, "carga_equipamentos_csv", load_id, file_name, sha256)
    return load_id


def registry_summary(plan: RegistryPlan, limit: int = 15) -> list[str]:
    lines = [
        f"Equipamentos no CSV: {plan.rows}",
        f"Novos: {len(plan.new)} · Alterados: {len(plan.changed)} · "
        f"A desactivar: {len(plan.deactivate)} · A reactivar: {len(plan.reactivate)}",
    ]
    lines += [f"  ! {w}" for w in plan.warnings]
    for it in plan.new[:limit]:
        span = f"{it.service_start or '?'} → {it.service_end or 'em serviço'}"
        lines.append(f"  + {it.internal_number} {it.model} {it.serial_number or ''} ({span})")
    for k, diffs in list(plan.changed.items())[:limit]:
        for f, old, new in diffs:
            lines.append(f"  ~ {k[0]} {f}: {old!r} → {new!r}")
    for k in plan.deactivate[:limit]:
        lines.append(f"  - {k[0]} {k[1]} (deixa de vir no CSV: fica inactivo)")
    return lines
