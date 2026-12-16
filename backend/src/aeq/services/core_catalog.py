"""Catálogo de análises do CORE a partir da listagem exportada do Edeia (LIS).

Fluxo (pedido de 16/12/2026):

1. ``read_edeia_listing`` lê o Excel exportado do Edeia e valida-o (cabeçalhos obrigatórios,
   códigos válidos e sem duplicados, sigla e nome preenchidos). Um erro aborta a leitura.
2. ``plan_core_load`` compara a listagem com a base e devolve as diferenças: análises novas,
   campos alterados, análises a desactivar (deixaram de vir na listagem) e a reactivar.
   Não escreve nada.
3. ``apply_core_load`` aplica esse plano numa única transacção: regista a carga (ficheiro,
   SHA-256, quem, contagens), grava cada alteração no histórico e actualiza o catálogo.

Nada se apaga: uma análise ausente da listagem fica inactiva e o histórico mostra quando.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import openpyxl
import psycopg
from psycopg.types.json import Jsonb

# Cabeçalho da listagem Edeia → campo do catálogo. As três primeiras são obrigatórias.
REQUIRED = {"Cod.Analise": "edeia_code", "Sigla": "sigla", "Nome": "name"}
OPTIONAL = {
    "Descrição": "description",
    "Amostra": "sample_type",
    "Metodo": "method",
    "Grupos de trabalho": "work_groups",
    "Ult. Modificação": "edeia_modified_at",
}
# Campos comparados entre cargas (por esta ordem no histórico).
FIELDS = (
    "sigla",
    "name",
    "description",
    "sample_type",
    "method",
    "work_groups",
    "edeia_modified_at",
)
_CODE = re.compile(r"^[0-9]+[A-Za-z/]?$")


class CatalogError(ValueError):
    """Listagem inválida: nada é carregado."""


@dataclass(frozen=True, slots=True)
class CoreAnalysis:
    edeia_code: str
    sigla: str
    name: str
    description: str | None = None
    sample_type: str | None = None
    method: str | None = None
    work_groups: tuple[str, ...] = ()
    edeia_modified_at: datetime | None = None

    def value(self, f: str) -> str | None:
        """Valor de um campo como texto (forma usada no histórico e nas comparações)."""
        v = getattr(self, f)
        if v is None:
            return None
        if isinstance(v, tuple):
            return "; ".join(v)
        if isinstance(v, datetime):
            return v.isoformat(sep=" ", timespec="seconds")
        return str(v)


@dataclass(slots=True)
class LoadPlan:
    rows: int
    new: list[CoreAnalysis] = field(default_factory=list)
    # código → [(campo, antigo, novo)]
    changed: dict[str, list[tuple[str, str | None, str | None]]] = field(default_factory=dict)
    deactivate: list[str] = field(default_factory=list)
    reactivate: list[str] = field(default_factory=list)
    incoming: dict[str, CoreAnalysis] = field(default_factory=dict)

    @property
    def empty(self) -> bool:
        return not (self.new or self.changed or self.deactivate or self.reactivate)


def _text(v: Any) -> str | None:
    if v is None:
        return None
    s = str(v).strip()
    return s or None


def _groups(v: Any) -> tuple[str, ...]:
    """'A; B; ' → ('A', 'B'), ordenado e sem repetidos (a ordem no Edeia não é significativa)."""
    s = _text(v)
    if not s:
        return ()
    return tuple(sorted({g.strip() for g in s.split(";") if g.strip()}))


def _when(v: Any, where: str) -> datetime | None:
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.replace(microsecond=0)
    try:
        return datetime.fromisoformat(str(v).strip()).replace(microsecond=0)
    except ValueError as exc:
        raise CatalogError(f"{where}: data inválida em 'Ult. Modificação': {v!r}") from exc


def read_edeia_listing(path: Path) -> list[CoreAnalysis]:
    """Lê e valida a listagem do Edeia (primeira folha; 1.ª linha = cabeçalhos)."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        ws = wb.worksheets[0]
        rows = ws.iter_rows(values_only=True)
        header = [(_text(h) or "") for h in next(rows, ())]
        missing = [h for h in REQUIRED if h not in header]
        if missing:
            raise CatalogError(f"Faltam colunas obrigatórias: {', '.join(missing)}")
        col = {h: header.index(h) for h in (*REQUIRED, *OPTIONAL) if h in header}
        out: list[CoreAnalysis] = []
        seen: dict[str, int] = {}
        for n, r in enumerate(rows, start=2):
            if all(v is None or str(v).strip() == "" for v in r):
                continue  # linha vazia

            def get(h: str, r: tuple[Any, ...] = r) -> Any:
                i = col.get(h)
                return r[i] if i is not None and i < len(r) else None

            code = _text(get("Cod.Analise"))
            if code is None or not _CODE.match(code):
                raise CatalogError(f"Linha {n}: código Edeia inválido: {code!r}")
            if code in seen:
                raise CatalogError(f"Linha {n}: código {code} repetido (linha {seen[code]})")
            seen[code] = n
            sigla, name = _text(get("Sigla")), _text(get("Nome"))
            if not sigla or not name:
                raise CatalogError(f"Linha {n}: código {code} sem sigla ou nome")
            out.append(
                CoreAnalysis(
                    edeia_code=code,
                    sigla=sigla,
                    name=name,
                    description=_text(get("Descrição")),
                    sample_type=_text(get("Amostra")),
                    method=_text(get("Metodo")),
                    work_groups=_groups(get("Grupos de trabalho")),
                    edeia_modified_at=_when(get("Ult. Modificação"), f"Linha {n}"),
                )
            )
        if not out:
            raise CatalogError("A listagem não tem linhas")
        return out
    finally:
        wb.close()


def _current(conn: psycopg.Connection[Any]) -> dict[str, tuple[CoreAnalysis, bool]]:
    rows = conn.execute(
        "SELECT edeia_code, sigla, name, description, sample_type, method, work_groups, "
        "edeia_modified_at, active FROM aeq.core_analysis"
    ).fetchall()
    return {
        r[0]: (
            CoreAnalysis(r[0], r[1], r[2], r[3], r[4], r[5], tuple(r[6]), r[7]),
            bool(r[8]),
        )
        for r in rows
    }


def plan_core_load(conn: psycopg.Connection[Any], listing: list[CoreAnalysis]) -> LoadPlan:
    """Diferenças entre a listagem e o catálogo actual (não escreve nada)."""
    current = _current(conn)
    plan = LoadPlan(rows=len(listing), incoming={a.edeia_code: a for a in listing})
    for a in listing:
        old = current.get(a.edeia_code)
        if old is None:
            plan.new.append(a)
            continue
        prev, active = old
        diffs = [(f, prev.value(f), a.value(f)) for f in FIELDS if prev.value(f) != a.value(f)]
        if diffs:
            plan.changed[a.edeia_code] = diffs
        if not active:
            plan.reactivate.append(a.edeia_code)
    plan.deactivate = sorted(
        c for c, (_, active) in current.items() if active and c not in plan.incoming
    )
    return plan


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def apply_core_load(
    conn: psycopg.Connection[Any],
    plan: LoadPlan,
    *,
    file_name: str,
    sha256: str,
    actor: str,
    note: str | None = None,
) -> int:
    """Aplica o plano numa transacção; devolve o id da carga. Plano vazio → nada a fazer."""
    if plan.empty:
        raise CatalogError("Sem diferenças face ao catálogo actual: nada a carregar")
    with conn.transaction():
        row = conn.execute(
            "INSERT INTO aeq.catalog_load (kind, file_name, file_sha256, loaded_by, n_rows, "
            "n_new, n_changed, n_deactivated, n_reactivated, note) "
            "VALUES ('core_analysis', %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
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

        def history(code: str, f: str, old: str | None, new: str | None) -> None:
            conn.execute(
                "INSERT INTO aeq.core_analysis_history "
                "(edeia_code, load_id, field, old_value, new_value) VALUES (%s, %s, %s, %s, %s)",
                (code, load_id, f, old, new),
            )

        for a in plan.new:
            conn.execute(
                "INSERT INTO aeq.core_analysis (edeia_code, sigla, name, description, "
                "sample_type, method, work_groups, edeia_modified_at, created_load_id, "
                "updated_load_id) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    a.edeia_code,
                    a.sigla,
                    a.name,
                    a.description,
                    a.sample_type,
                    a.method,
                    list(a.work_groups),
                    a.edeia_modified_at,
                    load_id,
                    load_id,
                ),
            )
            history(a.edeia_code, "*", None, "criada")
        for code in sorted(set(plan.changed) | set(plan.reactivate)):
            a = plan.incoming[code]
            for f, old, new in plan.changed.get(code, []):
                history(code, f, old, new)
            if code in plan.reactivate:
                history(code, "active", "false", "true")
            conn.execute(
                "UPDATE aeq.core_analysis SET sigla=%s, name=%s, description=%s, "
                "sample_type=%s, method=%s, work_groups=%s, edeia_modified_at=%s, "
                "active=true, updated_at=now(), updated_load_id=%s WHERE edeia_code=%s",
                (
                    a.sigla,
                    a.name,
                    a.description,
                    a.sample_type,
                    a.method,
                    list(a.work_groups),
                    a.edeia_modified_at,
                    load_id,
                    code,
                ),
            )
        for code in plan.deactivate:
            history(code, "active", "true", "false")
            conn.execute(
                "UPDATE aeq.core_analysis SET active=false, updated_at=now(), "
                "updated_load_id=%s WHERE edeia_code=%s",
                (load_id, code),
            )
        conn.execute(
            "INSERT INTO aeq.audit_log (actor, action, entity, entity_id, details) "
            "VALUES (%s, 'carga_catalogo', 'catalog_load', %s, %s)",
            (actor, str(load_id), Jsonb({"ficheiro": file_name, "sha256": sha256})),
        )
    return load_id


def plan_summary(plan: LoadPlan, limit: int = 15) -> list[str]:
    """Resumo legível do plano (para a linha de comandos)."""
    lines = [
        f"Linhas na listagem: {plan.rows}",
        f"Novas: {len(plan.new)} · Alteradas: {len(plan.changed)} · "
        f"A desactivar: {len(plan.deactivate)} · A reactivar: {len(plan.reactivate)}",
    ]
    for a in plan.new[:limit]:
        lines.append(f"  + {a.edeia_code} {a.sigla} — {a.name}")
    for code, diffs in list(plan.changed.items())[:limit]:
        for f, old, new in diffs:
            lines.append(f"  ~ {code} {f}: {old!r} → {new!r}")
    for code in plan.deactivate[:limit]:
        lines.append(f"  - {code} (deixa de vir na listagem: fica inactiva)")
    for code in plan.reactivate[:limit]:
        lines.append(f"  ↺ {code} (volta à listagem: reactivada)")
    return lines


def unmatched_analytes(conn: psycopg.Connection[Any]) -> list[tuple[int, str]]:
    """Analitos usados na avaliação sem análise activa correspondente no catálogo."""
    rows = conn.execute(
        "SELECT analyte_code, analyte_name FROM aeq.v_analyte_catalog "
        "WHERE edeia_code IS NULL OR NOT catalog_active ORDER BY 1"
    ).fetchall()
    return [(int(r[0]), str(r[1])) for r in rows]
