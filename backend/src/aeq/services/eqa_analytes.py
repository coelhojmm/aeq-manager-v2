"""Analitos inscritos por programa (programa × código Edeia) a partir da aplicação anterior.

Pedido de 16/12/2026: J. Coelho enviou ``analitos_programa.csv`` (exportação da aplicação
anterior; Windows-1252, separado por tabulação). Colunas: organizador, programa,
codigo_interno, referencia, cod_edeia, parametro, area, estado_programa_atual.

O comando ``analitos-programa`` lê o ficheiro, mostra as diferenças e só grava com
``--aplicar``. Regras:
  * o programa é identificado por (organizador, referencia = código do organizador);
  * referências que não existem no catálogo: se o organizador é conhecido e a referência não
    tem correspondência duvidosa, o programa é CRIADO (inscrição anual por definir); as
    referências listadas em ``config/catalogo-aeq/referencias_a_confirmar.csv`` ficam por
    resolver (não se cria nada) até o laboratório decidir;
  * o código interno só é preenchido quando falta; um código diferente do que está na base
    fica como aviso (não é alterado);
  * analitos que já existem e deixam de vir no ficheiro NÃO são desactivados (só listados);
  * códigos Edeia que não estão na listagem CORE activa ficam gravados, com aviso: incluem
    componentes de perfis (ex.: 101537 = componente do perfil 537).
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import psycopg

from aeq.services.core_catalog import CatalogError
from aeq.services.equipment import audit, new_load

COLUMNS = ("organizador", "programa", "codigo_interno", "referencia", "cod_edeia", "parametro")
# Nome do organizador na aplicação anterior → (código na base, nome, país)
PROVIDERS: dict[str, tuple[str, str, str | None]] = {
    "LABQUALITY": ("LABQUALITY", "Labquality", "Finlândia"),
    "ECAT": ("ECAT", "ECAT Foundation", "Países Baixos"),
    "INSA": ("INSA", "INSA — PNAEQ", "Portugal"),
    "NEQAS": ("UKNEQAS", "UK NEQAS", "Reino Unido"),
    "UK NEQAS": ("UKNEQAS", "UK NEQAS", "Reino Unido"),
    "RIQAS": ("RIQAS", "RIQAS — Randox", "Reino Unido"),
    "QUALITY CLUB": ("THERMOFISHER", "Thermo Fisher — Quality Club", None),
}
_CFG = Path(__file__).resolve().parents[4] / "config" / "catalogo-aeq"
PENDING_FILE = _CFG / "referencias_a_confirmar.csv"
ALIASES_FILE = _CFG / "correspondencias_referencia.csv"
INACTIVE_FILE = _CFG / "edeia_inactivos.csv"
_EDEIA_RE = re.compile(r"^[0-9]+[A-Za-z/]?$")
Key = tuple[str, str]  # (organizador na base, referência)


@dataclass(frozen=True, slots=True)
class AnalyteRow:
    provider: str
    reference: str
    programme: str
    internal_code: str | None
    edeia: str
    parameter: str
    area: str | None
    line: int

    @property
    def key(self) -> Key:
        return (self.provider, self.reference.upper())


@dataclass(slots=True)
class AnalytePlan:
    rows: int
    warnings: list[str]
    providers_new: list[tuple[str, str, str | None]] = field(default_factory=list)
    schemes_new: dict[Key, tuple[str, str | None]] = field(default_factory=dict)  # nome, código
    unresolved: dict[Key, str] = field(default_factory=dict)  # referência → motivo
    codes_fill: dict[Key, str] = field(default_factory=dict)
    new: list[AnalyteRow] = field(default_factory=list)
    changed: dict[tuple[Key, str], list[tuple[str, str | None, str | None]]] = field(
        default_factory=dict
    )
    reactivate: list[tuple[Key, str]] = field(default_factory=list)
    not_in_file: list[str] = field(default_factory=list)
    not_in_core: list[AnalyteRow] = field(default_factory=list)
    incoming: dict[tuple[Key, str], AnalyteRow] = field(default_factory=dict)
    scheme_ids: dict[Key, int] = field(default_factory=dict)
    analyte_ids: dict[tuple[Key, str], int] = field(default_factory=dict)
    deactivate: list[tuple[Key, str]] = field(default_factory=list)  # Edeia inactivo
    inactive_codes: dict[str, str] = field(default_factory=dict)

    @property
    def empty(self) -> bool:
        return not (
            self.providers_new
            or self.schemes_new
            or self.codes_fill
            or self.new
            or self.changed
            or self.reactivate
            or self.deactivate
        )


def _s(v: str | None) -> str | None:
    s = " ".join((v or "").split())
    return s or None


def _decode(raw: bytes) -> str:
    """UTF-8 (com ou sem BOM); senão Windows-1252 (exportações do Excel/Access em PT)."""
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252")


def load_pending(path: Path = PENDING_FILE) -> dict[Key, str]:
    """Referências da aplicação anterior com correspondência a confirmar (não se criam)."""
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as fh:
        out: dict[Key, str] = {}
        for r in csv.DictReader(fh, delimiter=";"):
            prov = PROVIDERS.get((r["organizador"] or "").strip().upper())
            if prov:
                out[(prov[0], r["referencia"].strip().upper())] = r["motivo"].strip()
        return out


def load_aliases(path: Path = ALIASES_FILE) -> dict[Key, Key]:
    """Referência da aplicação anterior → programa do catálogo (confirmado pelo laboratório).

    16/12/2026 (J. Coelho): ECAT 416 = ECAT 1001 (Homocysteine); "Screen 1" (ECAT, 1B) =
    INSA PNAEQ 1B (Coagulação).
    """
    if not path.exists():
        return {}
    out: dict[Key, Key] = {}
    with path.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh, delimiter=";"):
            src = PROVIDERS.get(r["organizador"].strip().upper())
            dst = PROVIDERS.get(r["organizador_destino"].strip().upper())
            if src is None or dst is None:
                raise CatalogError(f"Correspondência com organizador desconhecido: {r}")
            out[(src[0], r["referencia"].strip().upper())] = (
                dst[0],
                r["referencia_destino"].strip().upper(),
            )
    return out


def load_inactive(path: Path = INACTIVE_FILE) -> dict[str, str]:
    """Códigos Edeia inactivos (confirmados pelo laboratório) → nota."""
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as fh:
        return {
            r["cod_edeia"].strip(): r["nota"].strip() for r in csv.DictReader(fh, delimiter=";")
        }


def read_analytes_csv(path: Path) -> tuple[list[AnalyteRow], list[str]]:
    text = _decode(path.read_bytes())
    sample = text[:4096]
    try:
        dialect: Any = csv.Sniffer().sniff(sample, delimiters="\t;,")
    except csv.Error:
        dialect = csv.excel_tab
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    header = [h.strip() for h in reader.fieldnames or []]
    missing = [c for c in COLUMNS if c not in header]
    if missing:
        raise CatalogError(f"Faltam colunas: {', '.join(missing)}")
    rows: list[AnalyteRow] = []
    warnings: list[str] = []
    seen: dict[tuple[Key, str], int] = {}
    unknown: set[str] = set()
    for n, r in enumerate(reader, start=2):
        r = {(k or "").strip(): v for k, v in r.items()}
        if not any(_s(v) for v in r.values() if isinstance(v, str)):
            continue
        where = f"Linha {n}"
        org = (_s(r["organizador"]) or "").upper()
        prov = PROVIDERS.get(org)
        if prov is None:
            unknown.add(org)
            continue
        ref, edeia, param = _s(r["referencia"]), _s(r["cod_edeia"]), _s(r["parametro"])
        if not ref:
            raise CatalogError(f"{where}: sem referência do programa")
        if not edeia or not _EDEIA_RE.match(edeia):
            raise CatalogError(f"{where}: código Edeia inválido: {edeia!r}")
        if not param:
            raise CatalogError(f"{where}: sem parâmetro")
        estado = (_s(r.get("estado_programa_atual")) or "").lower()
        if estado and estado not in ("ativo", "activo"):
            warnings.append(f"{where}: programa {ref} no estado {estado!r} — ignorado")
            continue
        code = (_s(r["codigo_interno"]) or "").upper().replace(" ", "") or None
        row = AnalyteRow(
            prov[0], ref, _s(r["programa"]) or ref, code, edeia, param, _s(r.get("area")), n
        )
        k = (row.key, edeia)
        if k in seen:
            raise CatalogError(f"{where}: {ref} / {edeia} repetido (linha {seen[k]})")
        seen[k] = n
        rows.append(row)
    if unknown:
        raise CatalogError(f"Organizador desconhecido: {', '.join(sorted(unknown))}")
    if not rows:
        raise CatalogError("O ficheiro não tem analitos")
    # o mesmo programa tem de ter um só código interno no ficheiro
    codes: dict[Key, set[str]] = {}
    for row in rows:
        if row.internal_code:
            codes.setdefault(row.key, set()).add(row.internal_code)
    for pk, cs in codes.items():
        if len(cs) > 1:
            raise CatalogError(
                f"{pk[0]} {pk[1]}: vários códigos internos ({', '.join(sorted(cs))})"
            )
    return rows, warnings


def plan_analytes_load(
    conn: psycopg.Connection[Any],
    rows: list[AnalyteRow],
    warnings: list[str],
    pending: dict[Key, str] | None = None,
    aliases: dict[Key, Key] | None = None,
    inactive: dict[str, str] | None = None,
) -> AnalytePlan:
    pend = load_pending() if pending is None else pending
    alias = load_aliases() if aliases is None else aliases
    plan = AnalytePlan(rows=len(rows), warnings=list(warnings))
    plan.inactive_codes = load_inactive() if inactive is None else inactive
    remapped: list[AnalyteRow] = []
    for row in rows:
        dst = alias.get(row.key)
        if dst is not None:
            row = replace(row, provider=dst[0], reference=dst[1])
        remapped.append(row)
    for src, dst in alias.items():
        if any((r.provider, r.reference.upper()) == src for r in rows):
            plan.warnings.append(
                f"{src[0]} {src[1]} → {dst[0]} {dst[1]} (correspondência confirmada)"
            )
    rows = remapped
    providers = {r[0] for r in conn.execute("SELECT code FROM aeq.provider").fetchall()}
    for prov in sorted({r.provider for r in rows} - providers):
        meta = next(v for v in PROVIDERS.values() if v[0] == prov)
        plan.providers_new.append(meta)
    schemes: dict[Key, tuple[int, str | None]] = {}
    code_owner: dict[str, str] = {}
    for sid, prov, org, code in conn.execute(
        "SELECT s.id, p.code, s.org_code, s.code FROM aeq.scheme s "
        "JOIN aeq.provider p ON p.id = s.provider_id"
    ).fetchall():
        if org:
            schemes[(str(prov), str(org).upper())] = (int(sid), code)
        if code:
            code_owner[str(code).upper()] = str(prov)
    core = {str(r[0]) for r in conn.execute("SELECT edeia_code FROM aeq.core_analysis")}
    current: dict[tuple[Key, str], tuple[int, str, str | None, bool]] = {}
    for aid, prov, org, edeia, param, area, active in conn.execute(
        "SELECT a.id, p.code, s.org_code, a.edeia_code, a.parameter, a.area, a.active "
        "FROM aeq.scheme_analyte a JOIN aeq.scheme s ON s.id = a.scheme_id "
        "JOIN aeq.provider p ON p.id = s.provider_id"
    ).fetchall():
        current[((str(prov), str(org or "").upper()), str(edeia))] = (
            int(aid),
            str(param),
            area,
            bool(active),
        )

    by_prog: dict[Key, list[AnalyteRow]] = {}
    for row in rows:
        by_prog.setdefault(row.key, []).append(row)
    for k, lst in by_prog.items():
        first = lst[0]
        code = next((r.internal_code for r in lst if r.internal_code), None)
        if code and code_owner.get(code, k[0]) != k[0]:
            plan.warnings.append(
                f"{k[0]} {k[1]}: código interno {code} é de outro organizador "
                f"({code_owner[code]}) — não preenchido"
            )
            code = None
        if k in pend:
            plan.unresolved[k] = pend[k]
            continue
        hit = schemes.get(k)
        if hit is None:
            plan.schemes_new[k] = (first.programme, code)
        else:
            plan.scheme_ids[k] = hit[0]
            if code and not hit[1]:
                plan.codes_fill[k] = code
            elif code and str(hit[1]).upper() != code:
                plan.warnings.append(
                    f"{k[0]} {k[1]}: código interno na base {hit[1]} ≠ ficheiro {code} "
                    "(mantém-se o da base)"
                )
        for row in lst:
            ak = (k, row.edeia)
            plan.incoming[ak] = row
            if row.edeia not in core:
                plan.not_in_core.append(row)
            off = row.edeia in plan.inactive_codes
            cur = current.get(ak)
            if cur is None:
                plan.new.append(row)
                continue
            if off and cur[3]:
                plan.deactivate.append(ak)
            plan.analyte_ids[ak] = cur[0]
            diffs: list[tuple[str, str | None, str | None]] = [
                (f, old, new)
                for f, old, new in (
                    ("parameter", cur[1], row.parameter),
                    ("area", cur[2], row.area),
                )
                if new is not None and old != new
            ]
            if diffs:
                plan.changed[ak] = diffs
            if not cur[3] and not off:
                plan.reactivate.append(ak)
    for ak, cur in sorted(current.items()):
        if ak not in plan.incoming and ak[0] not in plan.unresolved and cur[3]:
            plan.not_in_file.append(f"{ak[0][0]} {ak[0][1]} / {ak[1]} {cur[1]}")
    if plan.not_in_core:
        plan.warnings.append(
            f"{len({r.edeia for r in plan.not_in_core})} código(s) Edeia fora da listagem CORE "
            "activa (gravados; ver detalhe)"
        )
    return plan


def apply_analytes_load(
    conn: psycopg.Connection[Any],
    plan: AnalytePlan,
    *,
    file_name: str,
    sha256: str,
    actor: str,
    note: str | None = None,
) -> int:
    if plan.empty:
        raise CatalogError("Sem diferenças: nada a carregar")
    with conn.transaction():
        load_id = new_load(conn, "eqa_analytes", plan, file_name, sha256, actor, note)
        for code, name, country in plan.providers_new:
            conn.execute(
                "INSERT INTO aeq.provider (code, name, country) VALUES (%s, %s, %s)",
                (code, name, country),
            )
        pid = {str(r[0]): int(r[1]) for r in conn.execute("SELECT code, id FROM aeq.provider")}
        for k, (pname, pcode) in plan.schemes_new.items():
            row = conn.execute(
                "INSERT INTO aeq.scheme (provider_id, org_code, code, name, org_code_by_lab, "
                "source, created_load_id, updated_load_id) "
                "VALUES (%s, %s, %s, %s, %s, 'carga', %s, %s) RETURNING id",
                (pid[k[0]], k[1], pcode, pname, k[0] == "UKNEQAS", load_id, load_id),
            ).fetchone()
            assert row is not None
            plan.scheme_ids[k] = int(row[0])
            _hist(conn, int(row[0]), load_id, "*", None, "criado (relação analito × programa)")
        for k, code in plan.codes_fill.items():
            sid = plan.scheme_ids[k]
            conn.execute(
                "UPDATE aeq.scheme SET code = %s, updated_at = now(), updated_load_id = %s "
                "WHERE id = %s",
                (code, load_id, sid),
            )
            _hist(conn, sid, load_id, "code", None, code)
        for row in plan.new:
            sid = plan.scheme_ids[row.key]
            conn.execute(
                "INSERT INTO aeq.scheme_analyte (scheme_id, edeia_code, parameter, area, "
                "active, created_load_id, updated_load_id) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (
                    sid,
                    row.edeia,
                    row.parameter,
                    row.area,
                    row.edeia not in plan.inactive_codes,
                    load_id,
                    load_id,
                ),
            )
            _hist(conn, sid, load_id, f"analito:{row.edeia}", None, row.parameter)
        for ak in sorted(set(plan.changed) | set(plan.reactivate)):
            row, aid, sid = plan.incoming[ak], plan.analyte_ids[ak], plan.scheme_ids[ak[0]]
            for f, old, new in plan.changed.get(ak, []):
                _hist(conn, sid, load_id, f"analito:{row.edeia}:{f}", old, new)
            if ak in plan.reactivate:
                _hist(conn, sid, load_id, f"analito:{row.edeia}:active", "false", "true")
            conn.execute(
                "UPDATE aeq.scheme_analyte SET parameter = %s, area = coalesce(%s, area), "
                "active = true, updated_at = now(), updated_load_id = %s WHERE id = %s",
                (row.parameter, row.area, load_id, aid),
            )
        for ak in plan.deactivate:
            sid = plan.scheme_ids[ak[0]]
            _hist(conn, sid, load_id, f"analito:{ak[1]}:active", "true", "false")
            conn.execute(
                "UPDATE aeq.scheme_analyte SET active = false, updated_at = now(), "
                "updated_load_id = %s WHERE id = %s",
                (load_id, plan.analyte_ids[ak]),
            )
        audit(conn, actor, "carga_analitos_programa", load_id, file_name, sha256)
    return load_id


def _hist(
    conn: psycopg.Connection[Any], sid: int, load_id: int, f: str, old: str | None, new: str | None
) -> None:
    conn.execute(
        "INSERT INTO aeq.scheme_history (scheme_id, load_id, field, old_value, new_value) "
        "VALUES (%s, %s, %s, %s, %s)",
        (sid, load_id, f, old, new),
    )


def analytes_summary(plan: AnalytePlan, limit: int = 15) -> list[str]:
    lines = [
        f"Linhas (programa × analito): {plan.rows}",
        f"Organizadores novos: {len(plan.providers_new)} · Programas novos: "
        f"{len(plan.schemes_new)} · Códigos internos a preencher: {len(plan.codes_fill)} · "
        f"Analitos novos: {len(plan.new)} · Alterados: {len(plan.changed)} · "
        f"Por resolver: {len(plan.unresolved)}",
    ]
    lines += [f"  ! {w}" for w in plan.warnings]
    for code, name, _ in plan.providers_new:
        lines.append(f"  + organizador {code}: {name}")
    for k, (pname, pcode) in plan.schemes_new.items():
        lines.append(f"  + programa {k[0]} {k[1]} ({pcode or 'sem código interno'}) — {pname}")
    for k, why in plan.unresolved.items():
        lines.append(f"  ? {k[0]} {k[1]}: {why} — analitos NÃO carregados")
    for k, code in list(plan.codes_fill.items())[:limit]:
        lines.append(f"  ~ {k[0]} {k[1]}: código interno → {code}")
    seen: set[str] = set()
    for r in plan.not_in_core:
        if r.edeia not in seen and len(seen) < limit:
            seen.add(r.edeia)
            lines.append(f"  · {r.edeia} {r.parameter} ({r.provider} {r.reference}): fora do CORE")
    for ak in plan.deactivate:
        lines.append(f"  - {ak[0][0]} {ak[0][1]} / {ak[1]}: Edeia inactivo — analito desactivado")
    for s in plan.not_in_file[:limit]:
        lines.append(f"  = {s}: não vem no ficheiro (mantém-se)")
    return lines
