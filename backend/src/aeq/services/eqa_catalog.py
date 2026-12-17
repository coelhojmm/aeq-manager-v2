"""Catálogo AEQ (organizadores, centros, programas e inscrições) a partir da tabela consolidada.

Pedido de 16/12/2026. Fonte inicial: ``ensaios_INSA_2027.xlsx`` (folha "Ensaios"), montada a
partir das mensagens de J. Coelho, do livro PNAEQ 2026 (INSA), do catálogo Labquality e do
site da ECAT. O comando ``catalogo-aeq`` lê o ficheiro, mostra as diferenças face à base e só
grava com ``--aplicar`` (mesmo mecanismo dos catálogos CORE e de equipamentos).

Regras:
  * Chave de um programa = (organizador, código do organizador). Os programas já criados pela
    importação de relatórios (L2, L15) são reconhecidos pelo código interno.
  * O código interno do laboratório (L2, N3, E38...) pode faltar: fica "a fornecer". Pode
    agrupar vários programas do mesmo organizador (E38 na ECAT), nunca de organizadores
    diferentes (migração 0011).
  * Uma célula VAZIA no ficheiro nunca apaga um valor que já está na base (pode ter sido
    preenchido na página): fica um aviso. Para limpar um valor, usar a página (com motivo).
  * Programas da base que não vêm no ficheiro NÃO são desactivados (a página é a fonte de
    verdade depois da carga inicial); são apenas listados.
  * UK NEQAS não usa códigos próprios: os códigos "3N".."22N" foram atribuídos pelo
    laboratório (J. Coelho, 16/12/2026) — ficam marcados como tal.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import openpyxl
import psycopg

from aeq.services.core_catalog import CatalogError
from aeq.services.equipment import audit, new_load

SHEET = "Ensaios"
REQUIRED = (
    "sigla_insa",
    "codigo_organizador",
    "organizador",
    "nome_original",
)
# Sigla da lista do laboratório → código do organizador na base.
SIGLA_PROVIDER = {
    "LQ": "LABQUALITY",
    "EF": "ECAT",
    "PNAEQ": "INSA",
    "NEQAS": "UKNEQAS",
    "RIQAS": "RIQAS",
}
# Distribuidor (texto da tabela) → código do organizador/distribuidor na base.
DISTRIBUTOR = {"INSA (PNAEQ)": "INSA", "INSA": "INSA"}
# Organizadores cujos códigos foram atribuídos pelo laboratório.
LAB_ASSIGNED_ORG_CODE = {"NEQAS"}
ACCREDITATION = {
    "sim": "sim",
    "sim, com excepções": "parcial",
    "sim, com exceções": "parcial",
    "parcial": "parcial",
    "não": "nao",
    "nao": "nao",
}
ENROLMENT = {
    "sim": "inscrito",
    "inscrito": "inscrito",
    "a confirmar": "a_confirmar",
    "não": "nao_inscrito",
    "nao": "nao_inscrito",
    "não inscrito": "nao_inscrito",
}
# Coluna da tabela → coluna de `scheme` (campos geridos pela carga, por esta ordem).
COLUMN_MAP = {
    "codigo_interno_lab": "code",
    "codigo_insa": "distributor_code",
    "nome_original": "name",
    "nome_pt_insa": "name_pt",
    "nome_lista_jose": "name_short",
    "lingua_original": "language",
    "grupo_organizador": "group_name",
    "area_insa": "area",
    "ensaios_ano": "rounds_per_year",
    "ensaios_ano_texto": "rounds_text",
    "amostras": "samples_text",
    "parametros_pt": "parameters_text",
    "examinations_en": "examinations_en",
    "acreditado_17043": "accreditation",
    "acreditacao_texto": "accreditation_text",
    "resultados_por_conjunto": "results_per_set",
    "eqa3": "eqa3",
    "poct": "poct",
    "nota_insa": "notes",
    "responsavel_departamento": "responsible",
    "website": "website",
    "legenda_jose": "legend_mark",
    "fonte": "source_text",
}
FIELDS = (
    *COLUMN_MAP.values(),
    "org_code_by_lab",
    "distributor",
    "centre",
    "centre_inferred",
    "centre_note",
)
_ENROL_RE = re.compile(r"^inscricao_(\d{4})$")
_ORG_RE = re.compile(r"^(.*?)\s*\(([^()]+)\)\s*$")
Key = tuple[str, str]  # (código do organizador na base, código do programa no organizador)


@dataclass(frozen=True, slots=True)
class ProviderItem:
    code: str
    name: str
    country: str | None
    website: str | None


@dataclass(frozen=True, slots=True)
class SchemeItem:
    provider: str
    org_code: str
    values: dict[str, Any]  # campo → valor (None = célula vazia)
    enrolments: dict[int, tuple[str, int | None]]  # ano → (estado, ensaios previstos)
    line: int

    @property
    def key(self) -> Key:
        return (self.provider, self.org_code.upper())

    @property
    def label(self) -> str:
        code = self.values.get("code")
        return f"{self.provider} {self.org_code}" + (f" ({code})" if code else "")


@dataclass(slots=True)
class EqaPlan:
    rows: int
    warnings: list[str]
    providers_new: list[ProviderItem] = field(default_factory=list)
    providers_fill: dict[str, dict[str, str]] = field(default_factory=dict)
    centres_new: dict[str, tuple[str | None, str]] = field(default_factory=dict)
    new: list[SchemeItem] = field(default_factory=list)
    changed: dict[Key, list[tuple[str, str | None, str | None]]] = field(default_factory=dict)
    enrol: dict[Key, list[tuple[int, str | None, str, int | None]]] = field(default_factory=dict)
    not_in_file: list[str] = field(default_factory=list)
    incoming: dict[Key, SchemeItem] = field(default_factory=dict)
    ids: dict[Key, int] = field(default_factory=dict)
    # compatibilidade com catalog_load (esta carga não desactiva nem reactiva)
    deactivate: list[Key] = field(default_factory=list)
    reactivate: list[Key] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not (
            self.providers_new
            or self.providers_fill
            or self.centres_new
            or self.new
            or self.changed
            or self.enrol
        )


# ---------------------------------------------------------------------------------------------
# Leitura do ficheiro
# ---------------------------------------------------------------------------------------------
def _s(v: Any) -> str | None:
    if v is None:
        return None
    s = " ".join(str(v).split())
    return s or None


def _int(v: Any, where: str, col: str) -> int | None:
    s = _s(v)
    if s is None:
        return None
    try:
        return int(float(s.replace(",", ".")))
    except ValueError as exc:
        raise CatalogError(f"{where}: número inválido em {col!r}: {s!r}") from exc


def _yes(v: Any) -> bool | None:
    s = (_s(v) or "").lower()
    return True if s in ("sim", "true", "1", "x") else None


def parse_organiser(text: str) -> tuple[str, str | None]:
    """'Labquality (Finlândia)' → ('Labquality', 'Finlândia')."""
    m = _ORG_RE.match(text)
    return (m.group(1).strip(), m.group(2).strip()) if m else (text.strip(), None)


def parse_centre(text: str | None) -> tuple[str | None, bool, str | None]:
    """'UK NEQAS Haematology (inferido do website)' → (nome, inferido, nota).

    'DEKS (Dinamarca) — avalia os resultados' → ('DEKS (Dinamarca)', False, 'avalia os
    resultados').
    """
    if not text:
        return None, False, None
    inferred = "(inferido" in text
    text = re.sub(r"\s*\(inferido[^)]*\)", "", text).strip()
    name, _, note = text.partition(" — ")
    return name.strip() or None, inferred, (note.strip() or None)


def read_eqa_table(path: Path) -> tuple[list[SchemeItem], list[ProviderItem], list[str]]:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    if SHEET not in wb.sheetnames:
        raise CatalogError(f"O ficheiro não tem a folha {SHEET!r}")
    rows = list(wb[SHEET].iter_rows(values_only=True))
    wb.close()
    if not rows:
        raise CatalogError("Folha vazia")
    header = [_s(h) or "" for h in rows[0]]
    missing = [c for c in REQUIRED if c not in header]
    if missing:
        raise CatalogError(f"Faltam colunas: {', '.join(missing)}")
    col = {h: i for i, h in enumerate(header) if h}
    enrol_cols = {int(m.group(1)): c for c in col if (m := _ENROL_RE.match(c))}

    items: list[SchemeItem] = []
    providers: dict[str, ProviderItem] = {}
    warnings: list[str] = []
    seen: dict[Key, int] = {}
    seen_code: dict[str, tuple[str, int]] = {}
    for n, raw in enumerate(rows[1:], start=2):
        r = {h: raw[i] if i < len(raw) else None for h, i in col.items()}
        if not any(_s(v) for v in r.values()):
            continue
        where = f"Linha {n}"
        sigla = _s(r["sigla_insa"])
        prov = SIGLA_PROVIDER.get(sigla or "")
        if prov is None:
            raise CatalogError(f"{where}: sigla de organizador desconhecida: {sigla!r}")
        org_code = _s(r["codigo_organizador"])
        if not org_code:
            raise CatalogError(f"{where}: sem código do organizador")
        org_text = _s(r["organizador"]) or prov
        name, country = parse_organiser(org_text)
        if prov not in providers:
            providers[prov] = ProviderItem(prov, name, country, _s(r.get("website")))
        values: dict[str, Any] = {}
        for src, dst in COLUMN_MAP.items():
            v = r.get(src)
            if dst in ("rounds_per_year", "results_per_set"):
                values[dst] = _int(v, where, src)
            elif dst in ("eqa3", "poct"):
                values[dst] = _yes(v)
            elif dst == "accreditation":
                s = _s(v)
                if s is not None and s.lower() not in ACCREDITATION:
                    raise CatalogError(f"{where}: acreditação desconhecida: {s!r}")
                values[dst] = ACCREDITATION[s.lower()] if s else None
            elif dst == "code":
                values[dst] = (_s(v) or "").upper().replace(" ", "") or None
            elif dst == "language":
                values[dst] = (_s(v) or "").lower() or None
            else:
                values[dst] = _s(v)
        if not values["name"]:
            raise CatalogError(f"{where}: sem nome do programa")
        rp = values["rounds_per_year"]
        if rp is not None and not 1 <= rp <= 52:
            raise CatalogError(f"{where}: ensaios/ano fora de 1–52: {rp}")
        dist = _s(r.get("distribuidor"))
        if dist and dist not in DISTRIBUTOR:
            raise CatalogError(f"{where}: distribuidor desconhecido: {dist!r}")
        values["distributor"] = DISTRIBUTOR.get(dist or "")
        centre, inferred, note = parse_centre(_s(r.get("centro_colaborador")))
        values["centre"] = centre
        values["centre_inferred"] = inferred if centre else None
        values["centre_note"] = note
        values["org_code_by_lab"] = True if sigla in LAB_ASSIGNED_ORG_CODE else None
        enrol: dict[int, tuple[str, int | None]] = {}
        for year, c in enrol_cols.items():
            s = _s(r.get(c))
            if s is None:
                continue
            status = ENROLMENT.get(s.lower())
            if status is None:
                raise CatalogError(f"{where}: inscrição {year} desconhecida: {s!r}")
            enrol[year] = (status, rp)
        item = SchemeItem(prov, org_code, values, enrol, n)
        if item.key in seen:
            raise CatalogError(f"{where}: {item.label} repetido (linha {seen[item.key]})")
        seen[item.key] = n
        if values["code"]:
            # o código interno pode agrupar programas do MESMO organizador (ex.: E38 na ECAT)
            other = seen_code.get(values["code"])
            if other is not None and other[0] != prov:
                raise CatalogError(
                    f"{where}: código interno {values['code']} já usado por outro organizador "
                    f"(linha {other[1]})"
                )
            seen_code.setdefault(values["code"], (prov, n))
        items.append(item)
    if not items:
        raise CatalogError("A tabela não tem programas")
    no_code = sum(1 for i in items if not i.values["code"])
    if no_code:
        warnings.append(f"{no_code} programa(s) sem código interno do laboratório (a fornecer)")
    for year in sorted(enrol_cols):
        pend = sum(1 for i in items if i.enrolments.get(year, ("",))[0] == "a_confirmar")
        if pend:
            warnings.append(f"Inscrição {year}: {pend} programa(s) a confirmar")
    inferred_n = sum(1 for i in items if i.values["centre_inferred"])
    if inferred_n:
        warnings.append(f"{inferred_n} programa(s) com centro gestor deduzido (a confirmar)")
    return items, list(providers.values()), warnings


# ---------------------------------------------------------------------------------------------
# Plano (diferenças face à base)
# ---------------------------------------------------------------------------------------------
def _txt(v: Any) -> str | None:
    if v is None:
        return None
    if isinstance(v, bool):
        return "true" if v else "false"
    return str(v)


_SCHEME_SELECT = (
    "SELECT s.id, p.code, s.org_code, s.code, s.distributor_code, s.name, s.name_pt, "
    "s.name_short, s.language, s.group_name, s.area, s.rounds_per_year, s.rounds_text, "
    "s.samples_text, s.parameters_text, s.examinations_en, s.accreditation, "
    "s.accreditation_text, s.results_per_set, s.eqa3, s.poct, s.notes, s.responsible, "
    "s.website, s.legend_mark, s.source_text, s.org_code_by_lab, d.code, c.name, "
    "s.centre_inferred, s.centre_note "
    "FROM aeq.scheme s JOIN aeq.provider p ON p.id = s.provider_id "
    "LEFT JOIN aeq.provider d ON d.id = s.distributor_id "
    "LEFT JOIN aeq.eqa_centre c ON c.id = s.centre_id"
)
_SELECT_FIELDS = (
    "code",
    "distributor_code",
    "name",
    "name_pt",
    "name_short",
    "language",
    "group_name",
    "area",
    "rounds_per_year",
    "rounds_text",
    "samples_text",
    "parameters_text",
    "examinations_en",
    "accreditation",
    "accreditation_text",
    "results_per_set",
    "eqa3",
    "poct",
    "notes",
    "responsible",
    "website",
    "legend_mark",
    "source_text",
    "org_code_by_lab",
    "distributor",
    "centre",
    "centre_inferred",
    "centre_note",
)


def plan_eqa_load(
    conn: psycopg.Connection[Any],
    items: list[SchemeItem],
    providers: list[ProviderItem],
    warnings: list[str],
) -> EqaPlan:
    plan = EqaPlan(rows=len(items), warnings=list(warnings), incoming={i.key: i for i in items})
    existing_p = {
        r[0]: (r[1], r[2])
        for r in conn.execute("SELECT code, country, website FROM aeq.provider").fetchall()
    }
    needed = {i.provider for i in items} | {
        i.values["distributor"] for i in items if i.values["distributor"]
    }
    by_code = {p.code: p for p in providers}
    for code in sorted(needed):
        p = by_code.get(code) or ProviderItem(code, code, None, None)
        if code not in existing_p:
            plan.providers_new.append(p)
            continue
        fill = {
            k: v
            for k, v, cur in (
                ("country", p.country, existing_p[code][0]),
                ("website", p.website, existing_p[code][1]),
            )
            if v and not cur
        }
        if fill:
            plan.providers_fill[code] = fill
    centres = {r[0] for r in conn.execute("SELECT name FROM aeq.eqa_centre").fetchall()}
    for it in items:
        c = it.values["centre"]
        if c and c not in centres and c not in plan.centres_new:
            # centro gestor = pertence ao organizador (o nome começa pelo do organizador)
            prov_name = by_code[it.provider].name if it.provider in by_code else it.provider
            gestor = c.lower().startswith(prov_name.split(" (")[0].lower())
            plan.centres_new[c] = (
                it.provider if gestor else None,
                "gestor" if gestor else "colaborador",
            )

    current: dict[Key, tuple[int, dict[str, Any]]] = {}
    by_internal: dict[tuple[str, str], Key] = {}
    unkeyed: dict[tuple[str, str], tuple[int, dict[str, Any]]] = {}
    internal_owner: dict[str, str] = {}  # código interno → organizador que o usa
    for r in conn.execute(_SCHEME_SELECT).fetchall():
        sid, prov, org = int(r[0]), str(r[1]), r[2]
        vals = dict(zip(_SELECT_FIELDS, r[3:], strict=True))
        if vals["code"]:
            internal_owner[str(vals["code"]).upper()] = prov
        if org:
            k = (prov, str(org).upper())
            current[k] = (sid, vals)
            if vals["code"]:
                by_internal[(prov, str(vals["code"]).upper())] = k
        elif vals["code"]:
            unkeyed[(prov, str(vals["code"]).upper())] = (sid, vals)
    enrol_cur: dict[tuple[int, int], tuple[str, int | None]] = {
        (int(r[0]), int(r[1])): (str(r[2]), r[3])
        for r in conn.execute(
            "SELECT scheme_id, year, status, rounds_planned FROM aeq.scheme_enrolment"
        ).fetchall()
    }

    matched: set[int] = set()
    for it in items:
        code = it.values["code"]
        hit = current.get(it.key)
        if hit is None and code and (it.provider, code) in unkeyed:
            hit = unkeyed[(it.provider, code)]
            plan.changed.setdefault(it.key, []).append(("org_code", None, it.org_code))
        if code and internal_owner.get(code, it.provider) != it.provider:
            raise CatalogError(
                f"Linha {it.line}: código interno {code} já é usado por outro organizador"
            )
        if hit is None:
            plan.new.append(it)
            continue
        sid, vals = hit
        matched.add(sid)
        plan.ids[it.key] = sid
        diffs = plan.changed.get(it.key, [])
        for f in FIELDS:
            new, old = _txt(it.values.get(f)), _txt(vals.get(f))
            if new == old:
                continue
            if new is None:
                if f not in ("org_code_by_lab", "centre_inferred"):
                    plan.warnings.append(f"{it.label}: {f} vazio no ficheiro — mantém-se {old!r}")
                continue
            if f in ("org_code_by_lab", "centre_inferred") and new == "false" and old is None:
                continue
            diffs.append((f, old, new))
        if diffs:
            plan.changed[it.key] = diffs
        for year, (status, rp) in sorted(it.enrolments.items()):
            cur = enrol_cur.get((sid, year))
            if cur is None or cur != (status, rp):
                plan.enrol.setdefault(it.key, []).append(
                    (year, f"{cur[0]} ({cur[1] or '?'}/ano)" if cur else None, status, rp)
                )
    for it in plan.new:
        for year, (status, rp) in sorted(it.enrolments.items()):
            plan.enrol.setdefault(it.key, []).append((year, None, status, rp))
    for k, (sid, vals) in sorted(current.items()):
        if sid not in matched:
            plan.not_in_file.append(
                f"{k[0]} {k[1]}" + (f" ({vals['code']})" if vals["code"] else "")
            )
    for (prov, code), (sid, _) in sorted(unkeyed.items()):
        if sid not in matched:
            plan.not_in_file.append(f"{prov} {code} (sem código do organizador)")
    return plan


# ---------------------------------------------------------------------------------------------
# Aplicação
# ---------------------------------------------------------------------------------------------
def _hist(
    conn: psycopg.Connection[Any],
    sid: int,
    load_id: int,
    f: str,
    old: str | None,
    new: str | None,
) -> None:
    conn.execute(
        "INSERT INTO aeq.scheme_history (scheme_id, load_id, field, old_value, new_value) "
        "VALUES (%s, %s, %s, %s, %s)",
        (sid, load_id, f, old, new),
    )


_DB_FIELDS = [f for f in FIELDS if f not in ("distributor", "centre")]


def _resolved(it: SchemeItem, providers: dict[str, int], centres: dict[str, int]) -> dict[str, Any]:
    out = {f: it.values.get(f) for f in _DB_FIELDS}
    out["org_code_by_lab"] = bool(out["org_code_by_lab"])
    out["centre_inferred"] = bool(out["centre_inferred"])
    out["distributor_id"] = providers.get(it.values["distributor"] or "")
    out["centre_id"] = centres.get(it.values["centre"] or "")
    return out


def apply_eqa_load(
    conn: psycopg.Connection[Any],
    plan: EqaPlan,
    *,
    file_name: str,
    sha256: str,
    actor: str,
    note: str | None = None,
) -> int:
    if plan.empty:
        raise CatalogError("Sem diferenças face ao catálogo actual: nada a carregar")
    with conn.transaction():
        load_id = new_load(conn, "eqa_catalog", plan, file_name, sha256, actor, note)
        for p in plan.providers_new:
            conn.execute(
                "INSERT INTO aeq.provider (code, name, country, website) VALUES (%s, %s, %s, %s)",
                (p.code, p.name, p.country, p.website),
            )
        for code, fill in plan.providers_fill.items():
            pset = ", ".join(f"{k} = %s" for k in fill)
            conn.execute(
                f"UPDATE aeq.provider SET {pset}, updated_at = now() WHERE code = %s",
                [*fill.values(), code],
            )
        providers = {
            str(r[0]): int(r[1])
            for r in conn.execute("SELECT code, id FROM aeq.provider").fetchall()
        }
        for name, (prov, role) in plan.centres_new.items():
            conn.execute(
                "INSERT INTO aeq.eqa_centre (provider_id, name, role) VALUES (%s, %s, %s)",
                (providers.get(prov or ""), name, role),
            )
        centres = {
            str(r[0]): int(r[1])
            for r in conn.execute("SELECT name, id FROM aeq.eqa_centre").fetchall()
        }
        for it in plan.new:
            rec = _resolved(it, providers, centres)
            cols = list(rec)
            row = conn.execute(
                f"INSERT INTO aeq.scheme (provider_id, org_code, {', '.join(cols)}, source, "
                f"created_load_id, updated_load_id) VALUES (%s, %s, "
                f"{', '.join(['%s'] * len(cols))}, 'carga', %s, %s) RETURNING id",
                [providers[it.provider], it.org_code, *rec.values(), load_id, load_id],
            ).fetchone()
            assert row is not None
            plan.ids[it.key] = int(row[0])
            _hist(conn, int(row[0]), load_id, "*", None, "criado")
        for k, diffs in plan.changed.items():
            it, sid = plan.incoming[k], plan.ids[k]
            rec = _resolved(it, providers, centres)
            sets: list[str] = []
            params: list[Any] = []
            for f, old, new in diffs:
                _hist(conn, sid, load_id, f, old, new)
                if f == "org_code":
                    sets.append("org_code = %s")
                    params.append(it.org_code)
                elif f in ("distributor", "centre"):
                    col = f"{f}_id"
                    sets.append(f"{col} = %s")
                    params.append(rec[col])
                else:
                    sets.append(f"{f} = %s")
                    params.append(rec[f])
            conn.execute(
                f"UPDATE aeq.scheme SET {', '.join(sets)}, updated_at = now(), "
                "updated_load_id = %s WHERE id = %s",
                [*params, load_id, sid],
            )
        for k, changes in plan.enrol.items():
            sid = plan.ids[k]
            for year, old, status, rp in changes:
                conn.execute(
                    "INSERT INTO aeq.scheme_enrolment (scheme_id, year, status, rounds_planned) "
                    "VALUES (%s, %s, %s, %s) ON CONFLICT (scheme_id, year) DO UPDATE SET "
                    "status = EXCLUDED.status, rounds_planned = EXCLUDED.rounds_planned, "
                    "updated_at = now()",
                    (sid, year, status, rp),
                )
                _hist(conn, sid, load_id, f"inscricao:{year}", old, f"{status} ({rp or '?'}/ano)")
        audit(conn, actor, "carga_catalogo_aeq", load_id, file_name, sha256)
    return load_id


def eqa_summary(plan: EqaPlan, limit: int = 15) -> list[str]:
    n_enrol = sum(len(v) for v in plan.enrol.values())
    lines = [
        f"Programas na tabela: {plan.rows}",
        f"Organizadores novos: {len(plan.providers_new)} · Centros novos: "
        f"{len(plan.centres_new)} · Programas novos: {len(plan.new)} · Alterados: "
        f"{len(plan.changed)} · Inscrições a gravar: {n_enrol}",
    ]
    lines += [f"  ! {w}" for w in plan.warnings]
    for p in plan.providers_new:
        lines.append(f"  + organizador {p.code}: {p.name} ({p.country or '?'})")
    for c, (prov, role) in plan.centres_new.items():
        lines.append(f"  + centro {role}: {c}" + (f" [{prov}]" if prov else ""))
    for it in plan.new[:limit]:
        lines.append(f"  + {it.label} — {it.values['name']}")
    if len(plan.new) > limit:
        lines.append(f"  … mais {len(plan.new) - limit} programas novos")
    for k, diffs in list(plan.changed.items())[:limit]:
        for f, old, new in diffs:
            lines.append(f"  ~ {k[0]} {k[1]} {f}: {old!r} → {new!r}")
    for s in plan.not_in_file[:limit]:
        lines.append(f"  = {s}: não vem na tabela (mantém-se; gerir na página)")
    return lines
