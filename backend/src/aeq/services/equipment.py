"""Equipamentos do CORE a partir do "Plano de Acompanhamento" (Excel .xls ou .xlsx).

Mesmo fluxo do catálogo de análises (ver core_catalog.py):

1. ``read_equipment_plan`` lê o livro PLANO_ACOMPANHAMENTO-EQUIP. e valida-o. Erros graves
   (Nr. LAB inválido ou repetido, periodicidade que não se percebe) recusam o ficheiro todo;
   problemas de qualidade dos dados (ex.: número de série guardado como número com perda de
   precisão) ficam em ``warnings`` e o valor afectado fica vazio.
2. ``plan_equipment_load`` compara com a base (não escreve).
3. ``apply_equipment_load`` aplica numa transacção, com histórico e registo da carga.

Estrutura esperada (linha de cabeçalho com "Nr. LAB"): Nr. LAB | Designação | Marca | Modelo |
Imobilizado | Nr. de Série | (vazio) | Manutenção D S M A Outros | (vazio) |
Calibração/Verificação D S M A Outros. As linhas de legenda no fim são ignoradas.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import openpyxl
import psycopg
from psycopg.types.json import Jsonb

from aeq.services.core_catalog import CatalogError

SHEET = "PLANO_ACOMPANHAMENTO-EQUIP."
FIELDS = (
    "designation",
    "location_note",
    "lcin_code",
    "brand",
    "model",
    "asset_number",
    "serial_number",
    "notes",
)
EXECUTORS = ("L", "Lsr", "Lr", "E")
_NR = re.compile(r"^\s*([A-Za-z]+)\s*-\s*(\d+)\s*$")
_LCIN = re.compile(r"\[\s*(LCIN-\d+)\s*\]")
_SIMPLE = re.compile(r"^(?:(\d+)\s*x\s*)?\(?\s*(L|Lsr|Lr|E)\s*\)?$")  # L, Lsr, 2x(L)
_YEAR = re.compile(r"^(\d+)\s*x\s*Ano\s*\(\s*(L|Lsr|Lr|E)\s*\)$", re.IGNORECASE)
_WHEN = re.compile(r"^Qdo\s+necess[aá]rio\s*\(\s*(L|Lsr|Lr|E)\s*\)$", re.IGNORECASE)
_CONTRACT = re.compile(r"^Contrato\s+Ext\.?\s*\(\s*(L|Lsr|Lr|E)\s*\)$", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class PlanItem:
    activity: str  # manutencao | calibracao
    frequency: str  # D S M A quando_necessario contrato_externo
    times: int
    executor: str
    source_text: str

    def key(self) -> str:
        return f"{self.activity}:{self.frequency}:{self.times}x:{self.executor}"


@dataclass(frozen=True, slots=True)
class Equipment:
    internal_number: str  # CRL-101
    designation: str
    location_note: str | None
    lcin_code: str | None
    brand: str | None
    model: str
    asset_number: str | None
    serial_number: str | None
    notes: str | None = None  # "OBS"
    plan: tuple[PlanItem, ...] = ()

    def value(self, f: str) -> str | None:
        v = getattr(self, f)
        return None if v is None else str(v)

    def plan_text(self) -> str:
        return "; ".join(sorted(p.key() for p in self.plan))


@dataclass(slots=True)
class EquipmentListing:
    items: list[Equipment]
    warnings: list[str]


@dataclass(slots=True)
class EquipmentPlan:
    rows: int
    warnings: list[str]
    new: list[Equipment] = field(default_factory=list)
    changed: dict[str, list[tuple[str, str | None, str | None]]] = field(default_factory=dict)
    deactivate: list[str] = field(default_factory=list)
    reactivate: list[str] = field(default_factory=list)
    incoming: dict[str, Equipment] = field(default_factory=dict)

    @property
    def empty(self) -> bool:
        return not (self.new or self.changed or self.deactivate or self.reactivate)


def _text(v: Any) -> str | None:
    if v is None:
        return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = re.sub(r"\s+", " ", str(v)).strip()
    return s or None


def _serial(v: Any, where: str, warnings: list[str]) -> str | None:
    """Número de série como texto.

    O Excel guarda números com 15 algarismos significativos: um número de série longo
    guardado como número pode ter perdido algarismos (ficam zeros no fim). Guarda-se o valor
    tal como o Excel o tem, com aviso para confirmar na placa do equipamento. (16/12: o
    CRL-062 termina mesmo em zeros — confirmado por J. Coelho.)
    """
    if isinstance(v, float) and v.is_integer():
        if abs(v) >= 1e15:
            warnings.append(
                f"{where}: número de série longo guardado como número no Excel "
                f"({int(v)}) — confirmar na placa; preferir célula em texto."
            )
        return str(int(v))
    return _text(v)


def _parse_cell(activity: str, column: str, raw: Any, where: str) -> PlanItem | None:
    s = _text(raw)
    if s is None or s.upper() == "NA":
        return None
    if column in ("D", "S", "M", "A"):
        m = _SIMPLE.match(s)
        if m:
            return PlanItem(activity, column, int(m.group(1) or 1), m.group(2), s)
    else:
        if m := _YEAR.match(s):
            return PlanItem(activity, "A", int(m.group(1)), m.group(2), s)
        if m := _WHEN.match(s):
            return PlanItem(activity, "quando_necessario", 1, m.group(1), s)
        if m := _CONTRACT.match(s):
            return PlanItem(activity, "contrato_externo", 1, m.group(1), s)
    raise CatalogError(f"{where}: periodicidade não reconhecida em {column}: {s!r}")


def _sheet_rows(path: Path) -> list[list[Any]]:
    if path.suffix.lower() == ".xls":
        import xlrd

        book = xlrd.open_workbook(str(path))
        try:
            sh = book.sheet_by_name(SHEET)
        except xlrd.biffh.XLRDError as exc:
            raise CatalogError(f"O ficheiro não tem o livro {SHEET!r}") from exc
        return [sh.row_values(r) for r in range(sh.nrows)]
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        if SHEET not in wb.sheetnames:
            raise CatalogError(f"O ficheiro não tem o livro {SHEET!r}")
        return [list(r) for r in wb[SHEET].iter_rows(values_only=True)]
    finally:
        wb.close()


def read_equipment_plan(path: Path) -> EquipmentListing:
    rows = _sheet_rows(path)
    head = next(
        (i for i, r in enumerate(rows) if r and _text(r[0]) and _text(r[0]) == "Nr. LAB"), None
    )
    if head is None:
        raise CatalogError("Cabeçalho 'Nr. LAB' não encontrado")
    h = [(_text(x) or "") for x in rows[head]]
    expected = ["Nr. LAB", "Designação", "Marca", "Modelo", "Imobilizado", "Nr. de Série"]
    if h[:6] != expected:
        raise CatalogError(f"Colunas inesperadas: {h[:6]} (esperado {expected})")
    # Dois blocos D S M A Outros: manutenção (1.º) e calibração/verificação (2.º)
    blocks = [i for i in range(6, len(h) - 4) if h[i : i + 5] == ["D", "S", "M", "A", "Outros"]]
    if len(blocks) != 2:
        raise CatalogError("Esperados dois blocos 'D S M A Outros' (manutenção e calibração)")
    obs_col = h.index("OBS") if "OBS" in h else None  # coluna opcional de observações
    warnings: list[str] = []
    items: list[Equipment] = []
    seen: dict[str, int] = {}
    for n, r in enumerate(rows[head + 1 :], start=head + 2):
        first = _text(r[0]) if r else None
        if not first:
            continue
        m = _NR.match(first)
        if not m:
            if ":" in first:  # legenda (L: ..., E: ...)
                continue
            raise CatalogError(f"Linha {n}: Nr. LAB inválido: {first!r}")
        nr = f"{m.group(1).upper()}-{m.group(2)}"
        if nr in seen:
            raise CatalogError(f"Linha {n}: {nr} repetido (linha {seen[nr]})")
        seen[nr] = n
        where = f"Linha {n} ({nr})"
        desig_raw = _text(r[1]) or ""
        lcin = _LCIN.search(desig_raw)
        desig, _, loc = desig_raw.partition("|")
        desig = _text(_LCIN.sub("", desig)) or ""
        model = _text(r[3])
        if not desig or not model:
            raise CatalogError(f"{where}: sem designação ou modelo")
        asset = _text(r[4])
        obs = [
            o
            for o in [_text(r[obs_col]) if obs_col is not None and obs_col < len(r) else None]
            if o
        ]
        if asset and not asset.isdigit():
            # Regra de 16/12 (J. Coelho): texto no Imobilizado é uma observação (ex.:
            # equipamento emprestado a outro departamento) → vai para OBS.
            warnings.append(f"{where}: Imobilizado {asset!r} não é número — passou para OBS")
            obs.append(f"Imobilizado: {asset}")
            asset = None
        plan: list[PlanItem] = []
        for activity, start in zip(("manutencao", "calibracao"), blocks, strict=True):
            for k, col in enumerate(("D", "S", "M", "A", "Outros")):
                cell = r[start + k] if start + k < len(r) else None
                item = _parse_cell(activity, col, cell, where)
                if item:
                    plan.append(item)
        items.append(
            Equipment(
                internal_number=nr,
                designation=desig,
                location_note=_text(loc),
                lcin_code=lcin.group(1) if lcin else None,
                brand=_text(r[2]),
                model=model,
                asset_number=asset,
                serial_number=_serial(r[5], where, warnings),
                notes="; ".join(obs) or None,
                plan=tuple(plan),
            )
        )
    if not items:
        raise CatalogError("A listagem não tem equipamentos")
    return EquipmentListing(items, warnings)


def _current(conn: psycopg.Connection[Any]) -> dict[str, tuple[Equipment, bool]]:
    out: dict[str, tuple[Equipment, bool]] = {}
    plans: dict[int, list[PlanItem]] = {}
    for iid, act, freq, times, ex, src in conn.execute(
        "SELECT instrument_id, activity, frequency, times, executor, source_text "
        "FROM aeq.v_instrument_plan_current"
    ).fetchall():
        plans.setdefault(iid, []).append(PlanItem(act, freq, times, ex, src))
    for r in conn.execute(
        "SELECT id, internal_number, designation, location_note, lcin_code, brand, model, "
        "asset_number, serial_number, notes, active FROM aeq.instrument"
    ).fetchall():
        out[r[1]] = (
            Equipment(
                r[1],
                r[2] or "",
                r[3],
                r[4],
                r[5],
                r[6],
                r[7],
                r[8],
                r[9],
                tuple(plans.get(r[0], [])),
            ),
            bool(r[10]),
        )
    return out


def plan_equipment_load(conn: psycopg.Connection[Any], listing: EquipmentListing) -> EquipmentPlan:
    current = _current(conn)
    plan = EquipmentPlan(
        rows=len(listing.items),
        warnings=listing.warnings,
        incoming={e.internal_number: e for e in listing.items},
    )
    for e in listing.items:
        old = current.get(e.internal_number)
        if old is None:
            plan.new.append(e)
            continue
        prev, active = old
        diffs = [(f, prev.value(f), e.value(f)) for f in FIELDS if prev.value(f) != e.value(f)]
        if prev.plan_text() != e.plan_text():
            diffs.append(("plano", prev.plan_text() or None, e.plan_text() or None))
        if diffs:
            plan.changed[e.internal_number] = diffs
        if not active:
            plan.reactivate.append(e.internal_number)
    plan.deactivate = sorted(
        nr for nr, (_, active) in current.items() if active and nr not in plan.incoming
    )
    return plan


def apply_equipment_load(
    conn: psycopg.Connection[Any],
    plan: EquipmentPlan,
    *,
    file_name: str,
    sha256: str,
    actor: str,
    note: str | None = None,
) -> int:
    if plan.empty:
        raise CatalogError("Sem diferenças face ao registo actual: nada a carregar")
    with conn.transaction():
        row = conn.execute(
            "INSERT INTO aeq.catalog_load (kind, file_name, file_sha256, loaded_by, n_rows, "
            "n_new, n_changed, n_deactivated, n_reactivated, note) "
            "VALUES ('equipment', %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (
                file_name,
                sha256,
                actor,
                plan.rows,
                len(plan.new),
                len(plan.changed),
                len(plan.deactivate),
                len(plan.reactivate),
                note,
            ),
        ).fetchone()
        assert row is not None
        load_id = int(row[0])

        def history(iid: int, f: str, old: str | None, new: str | None) -> None:
            conn.execute(
                "INSERT INTO aeq.instrument_history "
                "(instrument_id, load_id, field, old_value, new_value) "
                "VALUES (%s, %s, %s, %s, %s)",
                (iid, load_id, f, old, new),
            )

        def write_plan(iid: int, e: Equipment) -> None:
            for p in e.plan:
                conn.execute(
                    "INSERT INTO aeq.instrument_plan (instrument_id, load_id, activity, "
                    "frequency, times, executor, source_text) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                    (iid, load_id, p.activity, p.frequency, p.times, p.executor, p.source_text),
                )

        values = FIELDS
        for e in plan.new:
            r = conn.execute(
                "INSERT INTO aeq.instrument (internal_number, designation, location_note, "
                "lcin_code, brand, model, asset_number, serial_number, notes, created_load_id, "
                "updated_load_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                (e.internal_number, *(getattr(e, v) for v in values), load_id, load_id),
            ).fetchone()
            assert r is not None
            history(int(r[0]), "*", None, "criado")
            write_plan(int(r[0]), e)
        ids = dict(conn.execute("SELECT internal_number, id FROM aeq.instrument").fetchall())
        for nr in sorted(set(plan.changed) | set(plan.reactivate)):
            e, iid = plan.incoming[nr], int(ids[nr])
            diffs = plan.changed.get(nr, [])
            for f, old, new in diffs:
                history(iid, f, old, new)
            if nr in plan.reactivate:
                history(iid, "active", "false", "true")
            if any(f == "plano" for f, _, _ in diffs):
                write_plan(iid, e)
            conn.execute(
                "UPDATE aeq.instrument SET designation=%s, location_note=%s, lcin_code=%s, "
                "brand=%s, model=%s, asset_number=%s, serial_number=%s, notes=%s, active=true, "
                "updated_at=now(), updated_load_id=%s WHERE id=%s",
                (*(getattr(e, v) for v in values), load_id, iid),
            )
        for nr in plan.deactivate:
            iid = int(ids[nr])
            history(iid, "active", "true", "false")
            conn.execute(
                "UPDATE aeq.instrument SET active=false, updated_at=now(), updated_load_id=%s "
                "WHERE id=%s",
                (load_id, iid),
            )
        conn.execute(
            "INSERT INTO aeq.audit_log (actor, action, entity, entity_id, details) "
            "VALUES (%s, 'carga_equipamentos', 'catalog_load', %s, %s)",
            (actor, str(load_id), Jsonb({"ficheiro": file_name, "sha256": sha256})),
        )
    return load_id


def equipment_summary(plan: EquipmentPlan, limit: int = 15) -> list[str]:
    lines = [
        f"Equipamentos na listagem: {plan.rows}",
        f"Novos: {len(plan.new)} · Alterados: {len(plan.changed)} · "
        f"A desactivar: {len(plan.deactivate)} · A reactivar: {len(plan.reactivate)}",
    ]
    lines += [f"  ! {w}" for w in plan.warnings]
    for e in plan.new[:limit]:
        lines.append(f"  + {e.internal_number} {e.designation} — {e.brand} {e.model}")
    for nr, diffs in list(plan.changed.items())[:limit]:
        for f, old, new in diffs:
            lines.append(f"  ~ {nr} {f}: {old!r} → {new!r}")
    for nr in plan.deactivate[:limit]:
        lines.append(f"  - {nr} (deixa de vir na listagem: fica inactivo)")
    for nr in plan.reactivate[:limit]:
        lines.append(f"  ↺ {nr} (volta à listagem: reactivado)")
    return lines
