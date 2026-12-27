"""Aplicação FastAPI.

Arranque em desenvolvimento:

    AEQ_DATABASE_URL=postgresql://... AEQ_AUTH_MODE=dev \\
        uv run uvicorn aeq.api.app:app --reload

Documentação interactiva em /docs (OpenAPI; serve também para gerar os tipos do frontend).

Regras:
* Números decimais saem SEMPRE como texto (``"5.30"``), nunca como float — o frontend
  formata, mas não perde casas decimais nem introduz erros de arredondamento (invariante I7).
* Literais do relatório (``metrics_literal``) saem tal como foram extraídos.
* A escrita passa exclusivamente pelos serviços (``aeq.services``), que fazem auditoria.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from datetime import date
from decimal import Decimal
from typing import Annotated, Any
from urllib.parse import quote

import psycopg
from fastapi import Cookie, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from fastapi.responses import Response as RawResponse
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

from aeq.api.deps import COOKIE, Admin, Conn, Reader, Tech
from aeq.domain.treatment import treatment_state
from aeq.services import (
    analyte_search,
    auth,
    coverage,
    documents,
    eqa_catalog_admin,
    equipment_admin,
    heatmap,
    hypotheses,
    instrument_alias,
    records,
    report,
    sample_info,
    sigma_report,
    treatment,
)
from aeq.services import month_report as mreport
from aeq.services import month_report_export as mreport_export
from aeq.services import performance as perf_service
from aeq.services import period_report as preport
from aeq.services import period_report_export as preport_export
from aeq.services.evaluator import decision_target

app = FastAPI(
    title="AEQ Manager 2.0",
    version="2.0.0a0",
    description="Gestão da Avaliação Externa da Qualidade — API interna.",
)


@app.exception_handler(records.RecordError)
async def _record_error(_: Request, exc: records.RecordError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.exception_handler(equipment_admin.EquipmentError)
async def _equipment_error(_: Request, exc: equipment_admin.EquipmentError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.exception_handler(eqa_catalog_admin.SchemeError)
async def _scheme_error(_: Request, exc: eqa_catalog_admin.SchemeError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.exception_handler(auth.AuthError)
async def _auth_error(_: Request, exc: auth.AuthError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.exception_handler(psycopg.errors.InsufficientPrivilege)
async def _immutable(_: Request, exc: psycopg.errors.InsufficientPrivilege) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": str(exc).splitlines()[0]})


# ---------------------------------------------------------------------------------------------
# Utilitários
# ---------------------------------------------------------------------------------------------
def _plain(value: Any) -> Any:
    """Decimal → texto (I7), recursivamente."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, Mapping):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_plain(v) for v in value]
    return value


def _rows(conn: psycopg.Connection[Any], sql: str, params: Sequence[Any] = ()) -> list[Any]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(sql, params)
        return [_plain(r) for r in cur.fetchall()]


def _one(conn: psycopg.Connection[Any], sql: str, params: Sequence[Any], what: str) -> Any:
    rows = _rows(conn, sql, params)
    if not rows:
        raise HTTPException(404, f"{what} não encontrado")
    return rows[0]


# Linha de resultado com decisão vigente, valores do grupo e nome do analito.
RESULT_SELECT = """
SELECT d.result_key_id, s.code AS scheme_code, s.name AS scheme_name, d.round_label,
       d.sample_label, d.analyte_code, a.name AS analyte_name, d.status, d.value_kind,
       d.operator, d.value_numeric, d.qualitative, d.unit, d.target_numeric, d.target_type,
       d.version_no, d.outcome, d.justification, d.decision_group, d.comparison_reason,
       d.comparison_flags, d.group_n, d.bias_pct, d.bias_origin, d.sdi, d.sdi_origin,
       d.eta_pct, d.eta_source, d.sdi_limit, d.decided_at,
       r.metrics_literal, r.result_literal, r.target_literal, r.page AS source_page,
       (SELECT count(*) FROM v_result_comment_current c
         WHERE c.result_key_id = d.result_key_id) AS comment_count,
       (SELECT count(*) FROM case_result cr
         WHERE cr.result_key_id = d.result_key_id) AS case_count,
       i.internal_number AS instrument, i.model AS instrument_model,
       r.provider_analyte, pv.code AS provider_code,
       (SELECT tr.final_outcome FROM v_technical_review_current tr
         WHERE tr.decision_id = d.decision_id) AS final_outcome,
       (SELECT ic.status FROM case_result cr JOIN investigation_case ic ON ic.id = cr.case_id
         WHERE cr.result_key_id = d.result_key_id AND ic.status <> 'fechado'
         ORDER BY ic.id DESC LIMIT 1) AS open_case_status,
       EXISTS (SELECT 1 FROM case_result cr JOIN investigation_case ic ON ic.id = cr.case_id
         WHERE cr.result_key_id = d.result_key_id AND ic.status = 'fechado') AS has_closed_case
FROM v_decision_current d
JOIN scheme s ON s.id = d.scheme_id
JOIN provider pv ON pv.id = s.provider_id
JOIN analyte a ON a.code = d.analyte_code
JOIN raw_result r ON r.id = d.raw_result_id
LEFT JOIN instrument i ON i.id = d.instrument_id
"""


# ---------------------------------------------------------------------------------------------
# Leitura
# ---------------------------------------------------------------------------------------------
@app.get("/api/saude")
def health() -> dict[str, str]:
    return {"estado": "ok"}


@app.get("/api/utilizador")
def whoami(user: Reader) -> dict[str, str]:
    return {"utilizador": user.username, "nome": user.display_name, "perfil": user.role}


@app.get("/api/programas")
def schemes(conn: Conn, _: Reader) -> list[Any]:
    """Programas com resultados importados (selector do cabeçalho).

    O catálogo completo (incluindo programas sem resultados) está em /api/catalogo/programas.
    """
    return _rows(
        conn,
        "SELECT s.id, s.code, s.name, p.code AS provider, "
        "count(DISTINCT rk.round_label) AS rounds, count(rk.id) AS results "
        "FROM scheme s JOIN provider p ON p.id = s.provider_id "
        "JOIN result_key rk ON rk.scheme_id = s.id "
        "GROUP BY s.id, p.code ORDER BY s.code",
    )


@app.get("/api/catalogo/analises")
def core_catalog(
    conn: Conn,
    _: Reader,
    q: str | None = None,
    ativas: bool = True,
    limite: Annotated[int, Query(ge=1, le=2000)] = 200,
) -> list[Any]:
    """Catálogo de análises do CORE (Edeia). q procura no código, sigla ou nome."""
    where, params = [], []
    if ativas:
        where.append("active")
    if q:
        where.append("(edeia_code ILIKE %s OR sigla ILIKE %s OR name ILIKE %s)")
        like = f"%{q}%"
        params += [like, like, like]
    sql = (
        "SELECT edeia_code, sigla, name, sample_type, method, work_groups, active, "
        "created_at, updated_at FROM core_analysis"
        + (" WHERE " + " AND ".join(where) if where else "")
        + " ORDER BY sigla, edeia_code LIMIT %s"
    )
    return _rows(conn, sql, [*params, limite])


@app.get("/api/catalogo/analises/{code}/historico")
def core_catalog_history(code: str, conn: Conn, _: Reader) -> list[Any]:
    return _rows(
        conn,
        "SELECT h.field, h.old_value, h.new_value, h.changed_at, l.file_name, l.loaded_by "
        "FROM core_analysis_history h JOIN catalog_load l ON l.id = h.load_id "
        "WHERE h.edeia_code = %s ORDER BY h.id",
        (code,),
    )


_EQ_COLS = (
    "i.id, i.internal_number, i.designation, i.location_note, i.lcin_code, i.brand, i.model, "
    "i.asset_number, i.serial_number, i.notes, i.aeq_relevant, i.active, i.updated_at, i.area, "
    "i.line_name, i.robotics, i.service_start, i.service_end, i.obsolete, i.source"
)


@app.get("/api/equipamentos")
def equipment_list(
    conn: Conn,
    _: Reader,
    estado: Annotated[str, Query(pattern="^(em_servico|fora_de_servico|todos)$")] = "em_servico",
) -> list[Any]:
    """Equipamentos do CORE com o plano em vigor.

    estado: em_servico (activo e sem fim de serviço), fora_de_servico (substituídos,
    obsoletos ou desactivados) ou todos. Os eliminados nunca aparecem.
    """
    where = {
        "em_servico": "AND i.active AND i.service_end IS NULL ",
        "fora_de_servico": "AND NOT (i.active AND i.service_end IS NULL) ",
        "todos": "",
    }[estado]
    return _rows(
        conn,
        f"SELECT {_EQ_COLS}, "
        "(SELECT count(*) FROM instrument o WHERE o.internal_number = i.internal_number "
        " AND o.deleted_at IS NULL) AS same_number, "
        "(SELECT count(*) FROM result_key rk WHERE rk.instrument_id = i.id) AS result_count, "
        "coalesce(json_agg(json_build_object('activity', p.activity, 'frequency', "
        "p.frequency, 'times', p.times, 'executor', p.executor, 'text', p.source_text) "
        "ORDER BY p.activity, p.frequency) FILTER (WHERE p.id IS NOT NULL), '[]') AS plan "
        "FROM instrument i LEFT JOIN v_instrument_plan_current p ON p.instrument_id = i.id "
        f"WHERE i.deleted_at IS NULL {where}"
        "GROUP BY i.id ORDER BY i.internal_number, i.service_start NULLS FIRST",
    )


@app.get("/api/equipamentos/{iid}")
def equipment_detail(conn: Conn, _: Reader, iid: int) -> dict[str, Any]:
    """Equipamento + plano + histórico + outros equipamentos com o mesmo Nr. LAB."""
    row: dict[str, Any] = _one(
        conn,
        f"SELECT {_EQ_COLS}, i.created_at, "
        "(SELECT count(*) FROM result_key rk WHERE rk.instrument_id = i.id) AS result_count "
        "FROM instrument i WHERE i.id = %s AND i.deleted_at IS NULL",
        (iid,),
        "Equipamento",
    )
    row["plano"] = _rows(
        conn,
        "SELECT activity, frequency, times, executor, source_text FROM "
        "v_instrument_plan_current WHERE instrument_id = %s ORDER BY activity, frequency",
        (iid,),
    )
    row["historico"] = _rows(
        conn,
        "SELECT h.field, h.old_value, h.new_value, h.changed_at, "
        "coalesce(h.changed_by, l.loaded_by) AS changed_by, h.reason, l.file_name "
        "FROM instrument_history h LEFT JOIN catalog_load l ON l.id = h.load_id "
        "WHERE h.instrument_id = %s ORDER BY h.id DESC",
        (iid,),
    )
    row["mesmo_numero"] = _rows(
        conn,
        "SELECT id, model, serial_number, service_start, service_end, active FROM instrument "
        "WHERE internal_number = %s AND deleted_at IS NULL "
        "ORDER BY service_start NULLS FIRST, id",
        (row["internal_number"],),
    )
    return row


class EquipmentIn(BaseModel):
    """Campos do equipamento (só os enviados são alterados) + motivo obrigatório."""

    reason: str
    internal_number: str | None = None
    designation: str | None = None
    area: str | None = None
    line_name: str | None = None
    brand: str | None = None
    model: str | None = None
    serial_number: str | None = None
    asset_number: str | None = None
    lcin_code: str | None = None
    location_note: str | None = None
    notes: str | None = None
    robotics: bool | None = None
    service_start: date | None = None
    service_end: date | None = None
    obsolete: bool | None = None
    aeq_relevant: bool | None = None


class ReasonIn(BaseModel):
    reason: str


class EndServiceIn(BaseModel):
    service_end: date
    reason: str


class ActiveIn(BaseModel):
    active: bool
    reason: str


def _eq_fields(body: EquipmentIn) -> dict[str, Any]:
    return body.model_dump(exclude_unset=True, exclude={"reason"})


@app.post("/api/equipamentos", status_code=201)
def post_equipment(conn: Conn, admin: Admin, body: EquipmentIn) -> dict[str, int]:
    iid = equipment_admin.create_instrument(
        conn, _eq_fields(body), actor=admin.username, reason=body.reason
    )
    return {"id": iid}


@app.patch("/api/equipamentos/{iid}")
def patch_equipment(conn: Conn, admin: Admin, iid: int, body: EquipmentIn) -> dict[str, Any]:
    diffs = equipment_admin.update_instrument(
        conn, iid, _eq_fields(body), actor=admin.username, reason=body.reason
    )
    return {"id": iid, "alterados": [d.field for d in diffs]}


@app.post("/api/equipamentos/{iid}/fim-servico")
def post_end_service(conn: Conn, admin: Admin, iid: int, body: EndServiceIn) -> dict[str, int]:
    equipment_admin.end_service(
        conn, iid, body.service_end, actor=admin.username, reason=body.reason
    )
    return {"id": iid}


@app.post("/api/equipamentos/{iid}/estado")
def post_active(conn: Conn, admin: Admin, iid: int, body: ActiveIn) -> dict[str, int]:
    equipment_admin.set_active(conn, iid, body.active, actor=admin.username, reason=body.reason)
    return {"id": iid}


@app.post("/api/equipamentos/{iid}/eliminar")
def post_delete(conn: Conn, admin: Admin, iid: int, body: ReasonIn) -> dict[str, int]:
    """Eliminação lógica — só registos criados por engano e sem resultados ligados."""
    equipment_admin.delete_instrument(conn, iid, actor=admin.username, reason=body.reason)
    return {"id": iid}


# -------------------------------------------------------------------------------------------
# Catálogo AEQ (página «Programas AEQ») -------------------------------------------------------
_SCHEME_COLS = (
    "s.id, s.code, s.org_code, s.org_code_by_lab, s.distributor_code, s.name, s.name_pt, "
    "s.name_short, s.language, s.group_name, s.area, s.rounds_per_year, s.rounds_text, "
    "s.accreditation, s.results_per_set, s.eqa3, s.poct, s.responsible, s.legend_mark, "
    "s.active, s.source, s.centre_inferred, "
    "p.id AS provider_id, p.code AS provider, p.name AS provider_name, "
    "d.code AS distributor, d.name AS distributor_name, "
    "c.name AS centre, c.role AS centre_role"
)
_SCHEME_FROM = (
    "FROM scheme s JOIN provider p ON p.id = s.provider_id "
    "LEFT JOIN provider d ON d.id = s.distributor_id "
    "LEFT JOIN eqa_centre c ON c.id = s.centre_id "
)


@app.get("/api/catalogo/organizadores")
def eqa_providers(conn: Conn, _: Reader) -> list[Any]:
    """Organizadores com o número de programas (activos) e de distribuídos."""
    return _rows(
        conn,
        "SELECT p.id, p.code, p.name, p.country, p.website, p.active, "
        "(SELECT count(*) FROM scheme s WHERE s.provider_id = p.id AND s.active) AS schemes, "
        "(SELECT count(*) FROM scheme s WHERE s.distributor_id = p.id AND s.active) "
        "AS distributed FROM provider p ORDER BY p.name",
    )


@app.get("/api/catalogo/programas")
def eqa_schemes(conn: Conn, _: Reader) -> list[Any]:
    """Todos os programas do catálogo, com inscrições por ano e resultados importados."""
    return _rows(
        conn,
        f"SELECT {_SCHEME_COLS}, "
        "coalesce((SELECT json_agg(json_build_object('year', e.year, 'status', e.status, "
        "'rounds_planned', e.rounds_planned) ORDER BY e.year) FROM scheme_enrolment e "
        "WHERE e.scheme_id = s.id), '[]') AS enrolments, "
        "(SELECT count(DISTINCT rk.round_label) FROM result_key rk WHERE rk.scheme_id = s.id) "
        "AS rounds_imported, "
        "(SELECT count(*) FROM result_key rk WHERE rk.scheme_id = s.id) AS results, "
        "(SELECT count(*) FROM scheme_analyte a WHERE a.scheme_id = s.id AND a.active) "
        "AS analytes "
        f"{_SCHEME_FROM} ORDER BY p.name, s.code NULLS LAST, s.org_code",
    )


@app.get("/api/catalogo/programas/{sid}")
def eqa_scheme_detail(conn: Conn, _: Reader, sid: int) -> dict[str, Any]:
    """Programa + inscrições + analitos mapeados + rondas importadas + histórico."""
    row: dict[str, Any] = _one(
        conn,
        f"SELECT {_SCHEME_COLS}, s.samples_text, s.parameters_text, s.examinations_en, "
        "s.accreditation_text, s.notes, s.website, s.source_text, s.centre_note, "
        "s.created_at, s.updated_at, p.country AS provider_country "
        f"{_SCHEME_FROM} WHERE s.id = %s",
        (sid,),
        "Programa",
    )
    row["inscricoes"] = _rows(
        conn,
        "SELECT year, status, rounds_planned, notes, updated_at FROM scheme_enrolment "
        "WHERE scheme_id = %s ORDER BY year DESC",
        (sid,),
    )
    row["analitos"] = _rows(
        conn,
        "SELECT m.provider_name, m.analyte_code, a.name AS analyte_name, "
        "(SELECT count(*) FROM result_key rk WHERE rk.scheme_id = m.scheme_id "
        " AND rk.analyte_code = m.analyte_code) AS results "
        "FROM analyte_mapping m JOIN analyte a ON a.code = m.analyte_code "
        "WHERE m.scheme_id = %s ORDER BY a.name",
        (sid,),
    )
    # Analitos inscritos (código Edeia). Códigos 1NNXXX que não estão na listagem CORE são
    # componentes do perfil XXX (ex.: 101537 → 537 Urina II): mostra-se o perfil.
    row["analitos_inscritos"] = _rows(
        conn,
        "SELECT a.edeia_code, a.parameter, a.area, a.active, c.name AS core_name, "
        "c.sigla AS core_sigla, (c.edeia_code IS NOT NULL) AS in_core, "
        "pf.edeia_code AS profile_code, pf.name AS profile_name "
        "FROM scheme_analyte a LEFT JOIN core_analysis c ON c.edeia_code = a.edeia_code "
        "LEFT JOIN core_analysis pf ON c.edeia_code IS NULL AND a.edeia_code ~ '^1[0-9]{5}$' "
        " AND pf.edeia_code = ltrim(substr(a.edeia_code, 4), '0') "
        "WHERE a.scheme_id = %s ORDER BY a.active DESC, a.parameter",
        (sid,),
    )
    row["mesmo_codigo"] = _rows(
        conn,
        "SELECT o.id, o.org_code, coalesce(o.name_pt, o.name) AS name FROM scheme o "
        "JOIN scheme s ON s.id = %s WHERE o.id <> s.id AND s.code IS NOT NULL "
        "AND upper(o.code) = upper(s.code) ORDER BY o.org_code",
        (sid,),
    )
    row["rondas"] = _rows(
        conn,
        "SELECT rk.round_label, count(*) AS results FROM result_key rk "
        "WHERE rk.scheme_id = %s GROUP BY 1 ORDER BY 1",
        (sid,),
    )
    row["historico"] = _rows(
        conn,
        "SELECT h.field, h.old_value, h.new_value, h.changed_at, "
        "coalesce(h.changed_by, l.loaded_by) AS changed_by, h.reason, l.file_name "
        "FROM scheme_history h LEFT JOIN catalog_load l ON l.id = h.load_id "
        "WHERE h.scheme_id = %s ORDER BY h.id DESC",
        (sid,),
    )
    return row


class SchemeIn(BaseModel):
    """Campos do programa (só os enviados são alterados) + motivo obrigatório."""

    reason: str
    provider_id: int | None = None  # só na criação
    code: str | None = None
    org_code: str | None = None
    org_code_by_lab: bool | None = None
    distributor_code: str | None = None
    name: str | None = None
    name_pt: str | None = None
    name_short: str | None = None
    language: str | None = None
    group_name: str | None = None
    area: str | None = None
    rounds_per_year: int | None = None
    rounds_text: str | None = None
    samples_text: str | None = None
    parameters_text: str | None = None
    examinations_en: str | None = None
    accreditation: str | None = None
    accreditation_text: str | None = None
    results_per_set: int | None = None
    eqa3: bool | None = None
    poct: bool | None = None
    notes: str | None = None
    responsible: str | None = None
    website: str | None = None
    legend_mark: str | None = None
    centre_note: str | None = None


class EnrolmentIn(BaseModel):
    status: str
    rounds_planned: int | None = None
    notes: str | None = None
    reason: str


def _scheme_fields(body: SchemeIn) -> dict[str, Any]:
    return body.model_dump(exclude_unset=True, exclude={"reason", "provider_id"})


@app.post("/api/catalogo/programas", status_code=201)
def post_eqa_scheme(conn: Conn, admin: Admin, body: SchemeIn) -> dict[str, int]:
    if body.provider_id is None:
        raise HTTPException(422, "Indique o organizador")
    sid = eqa_catalog_admin.create_scheme(
        conn, body.provider_id, _scheme_fields(body), actor=admin.username, reason=body.reason
    )
    return {"id": sid}


@app.patch("/api/catalogo/programas/{sid}")
def patch_eqa_scheme(conn: Conn, admin: Admin, sid: int, body: SchemeIn) -> dict[str, Any]:
    if body.provider_id is not None:
        raise HTTPException(422, "O organizador de um programa não se altera")
    fields = eqa_catalog_admin.update_scheme(
        conn, sid, _scheme_fields(body), actor=admin.username, reason=body.reason
    )
    return {"id": sid, "alterados": fields}


@app.post("/api/catalogo/programas/{sid}/estado")
def post_eqa_scheme_active(conn: Conn, admin: Admin, sid: int, body: ActiveIn) -> dict[str, int]:
    eqa_catalog_admin.set_active(conn, sid, body.active, actor=admin.username, reason=body.reason)
    return {"id": sid}


@app.put("/api/catalogo/programas/{sid}/inscricoes/{year}")
def put_eqa_enrolment(
    conn: Conn, admin: Admin, sid: int, year: int, body: EnrolmentIn
) -> dict[str, int]:
    eqa_catalog_admin.set_enrolment(
        conn,
        sid,
        year,
        body.status,
        body.rounds_planned,
        body.notes,
        actor=admin.username,
        reason=body.reason,
    )
    return {"id": sid, "ano": year}


@app.get("/api/catalogo/cobertura")
def eqa_coverage(conn: Conn, _: Reader) -> dict[str, Any]:
    """Analitos inscritos × critérios × ETa: o que está pronto a avaliar e o que falta."""
    return coverage.compute_coverage(conn).as_dict()


@app.get("/api/catalogo/cobertura.xlsx")
def eqa_coverage_xlsx(conn: Conn, user: Reader) -> RawResponse:
    data = coverage.coverage_xlsx(coverage.compute_coverage(conn), generated_by=user.username)
    return RawResponse(
        data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="cobertura_criterios.xlsx"'},
    )


@app.get("/api/catalogo/cargas")
def catalog_loads(conn: Conn, _: Reader) -> list[Any]:
    return _rows(
        conn,
        "SELECT id, kind, file_name, file_sha256, loaded_by, loaded_at, n_rows, n_new, "
        "n_changed, n_deactivated, n_reactivated, note FROM catalog_load ORDER BY id DESC",
    )


@app.get("/api/resumo")
def summary(conn: Conn, _: Reader, programa: str | None = None) -> dict[str, Any]:
    """Contagens por decisão (grão: 1 resultado vigente) e por grupo de comparação."""
    where, params = ("WHERE s.code = %s", [programa]) if programa else ("", [])
    base = "FROM v_decision_current d JOIN scheme s ON s.id = d.scheme_id " + where
    return {
        "por_decisao": _rows(
            conn, f"SELECT d.outcome, count(*) AS n {base} GROUP BY 1 ORDER BY 1", params
        ),
        "por_grupo": _rows(
            conn,
            f"SELECT d.decision_group, count(*) AS n {base} GROUP BY 1 ORDER BY 1",
            params,
        ),
        "pendentes": len(records.pending_classification(conn)),
    }


def _with_decision_target(row: dict[str, Any]) -> dict[str, Any]:
    """Acrescenta o alvo do grupo usado na decisão (peer → alvo do organizador; todos → média)."""
    v = decision_target(
        row.get("decision_group"), row.get("target_numeric"), row.get("metrics_literal")
    )
    row["decision_target"] = None if v is None else str(v)
    row["treatment"] = treatment_state(
        row["outcome"], row["final_outcome"], row["open_case_status"], row["has_closed_case"]
    )
    # Equipamento declarado no relatório (literal) e o modelo a mostrar, com correcção registada.
    reported = (row.get("metrics_literal") or {}).get("instrument")
    shown, alias = instrument_alias.declared(
        row.get("provider_code"), row.get("scheme_code"), row.get("provider_analyte"), reported
    )
    row["instrument_reported"] = reported
    row["instrument_declared"] = shown
    row["instrument_alias_note"] = (
        f"{alias.note} (decidido por {alias.decided_by}, {alias.decided_on})" if alias else None
    )
    return row


@app.get("/api/resultados")
def results(
    conn: Conn,
    _: Reader,
    programa: str | None = None,
    ronda: str | None = None,
    analito: int | None = None,
    decisao: Annotated[list[str] | None, Query()] = None,
) -> list[Any]:
    filters: list[str] = []
    params: list[Any] = []
    for column, value in (
        ("s.code", programa),
        ("d.round_label", ronda),
        ("d.analyte_code", analito),
    ):
        if value is not None:
            filters.append(f"{column} = %s")
            params.append(value)
    if decisao:
        filters.append("d.outcome = ANY(%s)")
        params.append(decisao)
    where = ("WHERE " + " AND ".join(filters)) if filters else ""
    rows = _rows(
        conn,
        f"{RESULT_SELECT} {where} ORDER BY s.code, d.round_label, a.name, d.sample_label, "
        "i.internal_number NULLS FIRST",
        params,
    )
    return [_with_decision_target(r) for r in rows]


@app.get("/api/resultados/{result_key_id}/hipoteses")
def result_hypotheses(conn: Conn, _: Reader, result_key_id: int) -> list[dict[str, Any]]:
    """Hipóteses de causa sugeridas por regras (services/hypotheses.py). Só apoio: nunca
    alteram a decisão nem o caso."""
    head = _one(
        conn,
        "SELECT scheme_id FROM v_decision_current WHERE result_key_id = %s",
        (result_key_id,),
        "Resultado",
    )
    rows = [
        _with_decision_target(r)
        for r in _rows(conn, f"{RESULT_SELECT} WHERE d.scheme_id = %s", (head["scheme_id"],))
    ]
    return hypotheses.as_dicts(hypotheses.suggest(rows, result_key_id))


@app.get("/api/resultados/{result_key_id}")
def result_detail(conn: Conn, _: Reader, result_key_id: int) -> dict[str, Any]:
    """Resultado vigente + histórico de versões e decisões + comentários + casos ligados."""
    row = _with_decision_target(
        _one(conn, f"{RESULT_SELECT} WHERE d.result_key_id = %s", (result_key_id,), "Resultado")
    )
    row["versoes"] = _rows(
        conn,
        "SELECT rv.id, rv.version_no, rv.value_numeric, rv.target_numeric, rv.is_current, "
        "rv.created_at, rv.created_by, ce.kind AS correction_kind, ce.reason AS correction_reason "
        "FROM result_version rv LEFT JOIN correction_event ce ON ce.to_version_id = rv.id "
        "WHERE rv.result_key_id = %s ORDER BY rv.version_no",
        (result_key_id,),
    )
    row["alvo"] = _one(
        conn,
        "SELECT rv.target_type, rv.target_assignment, rv.target_u, rv.target_u_basis, "
        "rv.target_traceability, rv.commutability, rv.target_u_negligible, "
        "rv.comparison_group, rv.n_participants "
        "FROM result_version rv WHERE rv.result_key_id = %s AND rv.is_current",
        (result_key_id,),
        "Resultado",
    )
    row["decisoes"] = _rows(
        conn,
        "SELECT d.id, rv.version_no, d.outcome, d.justification, d.eta_pct, d.sdi_limit, "
        "d.comparison_group, d.is_current, d.created_at, d.created_by, "
        "c.file_name AS criteria_file, e.file_name AS eta_file "
        "FROM decision d JOIN result_version rv ON rv.id = d.result_version_id "
        "JOIN reference_table_version c ON c.id = d.criteria_table_id "
        "JOIN reference_table_version e ON e.id = d.eta_table_id "
        "WHERE rv.result_key_id = %s ORDER BY d.id",
        (result_key_id,),
    )
    row["comentarios"] = _rows(
        conn,
        "SELECT c.id, c.text, c.author, c.created_at, c.supersedes_id, "
        "NOT EXISTS (SELECT 1 FROM result_comment n WHERE n.supersedes_id = c.id) AS is_current "
        "FROM result_comment c WHERE c.result_key_id = %s ORDER BY c.id",
        (result_key_id,),
    )
    row["cronologia"] = _plain(treatment.timeline(conn, result_key_id=result_key_id))
    row["casos"] = _rows(
        conn,
        "SELECT ic.id, ic.status, ic.category, ic.subcategory, ic.opened_at "
        "FROM case_result cr JOIN investigation_case ic ON ic.id = cr.case_id "
        "WHERE cr.result_key_id = %s ORDER BY ic.id",
        (result_key_id,),
    )
    # Decisões finais após avaliação técnica (todas, a mais recente da decisão vigente vale).
    row["decisoes_finais"] = _rows(
        conn,
        "SELECT tr.id, tr.decision_id, tr.final_outcome, tr.justification, tr.reviewer, "
        "tr.created_at, d.is_current AS decisao_vigente "
        "FROM technical_review tr JOIN decision d ON d.id = tr.decision_id "
        "JOIN result_version rv ON rv.id = d.result_version_id "
        "WHERE rv.result_key_id = %s ORDER BY tr.id",
        (result_key_id,),
    )
    # PDF de onde veio o valor vigente (o da versão corrente, não o da última importação).
    origin = _one(
        conn,
        "SELECT doc.id AS document_id, doc.original_name AS nome, doc.sha256, r.page AS pagina "
        "FROM result_version rv JOIN raw_result r ON r.id = rv.raw_result_id "
        "JOIN extraction_run er ON er.id = r.extraction_run_id "
        "JOIN document doc ON doc.id = er.document_id "
        "WHERE rv.result_key_id = %s AND rv.is_current",
        (result_key_id,),
        "Documento",
    )
    origin["estado"] = documents.read_original(origin["sha256"], documents.storage_dir())[0]
    row["origem"] = origin
    return dict(row)


@app.get("/api/tratamento")
def treatment_list(conn: Conn, _: Reader, analito: int | None = None) -> dict[str, Any]:
    """Lista única de tratamento, em todos os programas: resultados por tratar, em tratamento,
    tratados ou comentados, e os respectivos casos. Com ``analito``: o histórico desse analito."""
    rows = [
        _with_decision_target(r)
        for r in _rows(
            conn,
            f"{RESULT_SELECT} WHERE (d.outcome IN ('falha', 'avaliacao_tecnica') "
            "OR EXISTS (SELECT 1 FROM result_comment c WHERE c.result_key_id = d.result_key_id) "
            "OR EXISTS (SELECT 1 FROM case_result cr WHERE cr.result_key_id = d.result_key_id)) "
            "AND (%s::int IS NULL OR d.analyte_code = %s) "
            "ORDER BY s.code, d.round_label, a.name, d.sample_label, "
            "i.internal_number NULLS FIRST",
            (analito, analito),
        )
    ]
    out: dict[str, Any] = _plain(treatment.work_items(conn, rows))
    if analito is not None:
        out["casos"] = [c for c in out["casos"] if c["result_key_ids"]]
    return out


@app.get("/api/documentos/{document_id}/pdf")
def original_pdf(conn: Conn, _: Reader, document_id: int) -> RawResponse:
    """PDF original, só com sessão iniciada e só se a impressão digital conferir."""
    doc = _one(
        conn,
        "SELECT original_name, sha256 FROM document WHERE id = %s",
        (document_id,),
        "Documento",
    )
    state, data = documents.read_original(doc["sha256"], documents.storage_dir())
    if state == "em_falta":
        raise HTTPException(404, "O PDF original não está no arquivo")
    if data is None:
        raise HTTPException(409, "O ficheiro arquivado não corresponde ao PDF importado")
    name = quote(doc["original_name"], safe="")
    return RawResponse(
        data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{name}",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@app.get("/api/analitos/{analyte_code}/serie")
def analyte_series(
    conn: Conn, _: Reader, analyte_code: int, programa: str | None = None
) -> dict[str, Any]:
    """Série temporal de um analito (para os gráficos de tendência e do triângulo ETa)."""
    analyte = _one(
        conn, "SELECT code, name FROM analyte WHERE code = %s", (analyte_code,), "Analito"
    )
    params: list[Any] = [analyte_code]
    extra = ""
    if programa:
        extra = " AND s.code = %s"
        params.append(programa)
    analyte["pontos"] = _rows(
        conn,
        f"{RESULT_SELECT} WHERE d.analyte_code = %s{extra} ORDER BY d.round_label, d.sample_label",
        params,
    )
    return dict(analyte)


@app.get("/api/pendentes")
def pending(conn: Conn, _: Reader) -> list[Any]:
    return [_plain(p.__dict__) for p in records.pending_classification(conn)]


@app.get("/api/ocorrencias")
def round_events(conn: Conn, _: Reader, programa: str | None = None) -> list[Any]:
    where, params = ("WHERE s.code = %s", [programa]) if programa else ("", [])
    return _rows(
        conn,
        "SELECT e.*, s.code AS scheme_code FROM round_event e JOIN scheme s ON s.id = e.scheme_id "
        f"{where} ORDER BY e.id",
        params,
    )


@app.get("/api/casos")
def cases(conn: Conn, _: Reader, estado: str | None = None) -> list[Any]:
    where, params = ("WHERE ic.status = %s", [estado]) if estado else ("", [])
    return _rows(
        conn,
        "SELECT ic.*, s.code AS scheme_code, "
        "(SELECT array_agg(result_key_id ORDER BY result_key_id) FROM case_result cr "
        " WHERE cr.case_id = ic.id) AS result_key_ids, "
        "(SELECT count(*) FROM case_action ca WHERE ca.case_id = ic.id) AS n_accoes "
        f"FROM investigation_case ic LEFT JOIN scheme s ON s.id = ic.scheme_id {where} "
        "ORDER BY ic.id",
        params,
    )


@app.get("/api/casos/{case_id}")
def case_detail(conn: Conn, _: Reader, case_id: int) -> dict[str, Any]:
    row = _one(conn, "SELECT * FROM investigation_case WHERE id = %s", (case_id,), "Caso")
    row["resultados"] = _rows(
        conn,
        f"{RESULT_SELECT} WHERE d.result_key_id IN "
        "(SELECT result_key_id FROM case_result WHERE case_id = %s)",
        (case_id,),
    )
    row["accoes"] = _rows(
        conn, "SELECT * FROM case_action WHERE case_id = %s ORDER BY id", (case_id,)
    )
    row["historico"] = _rows(
        conn,
        "SELECT at, operation, snapshot FROM case_history WHERE case_id = %s ORDER BY id",
        (case_id,),
    )
    row["resultados"] = [_with_decision_target(r) for r in row["resultados"]]
    row["notas"] = _rows(
        conn,
        "SELECT id, text, event_date, author, created_at FROM v_case_note_current "
        "WHERE case_id = %s ORDER BY coalesce(event_date, created_at::date), id",
        (case_id,),
    )
    row["cronologia"] = _plain(treatment.timeline(conn, case_id=case_id))
    row["rondas_seguintes"] = treatment.next_rounds(conn, row["resultados"])
    row["pendentes_fecho"] = (
        [] if row["status"] == "fechado" else records.closure_problems(conn, case_id)
    )
    return dict(row)


# ---------------------------------------------------------------------------------------------
# Escrita (o autor é sempre o utilizador autenticado, nunca um campo do corpo)
# ---------------------------------------------------------------------------------------------
class CommentIn(BaseModel):
    text: str = Field(min_length=3)
    event_date: date | None = None
    supersedes_id: int | None = None


class RoundEventIn(BaseModel):
    scheme_code: str
    round_label: str
    kind: str
    effect: str
    text: str = Field(min_length=5)
    analyte_codes: list[int] | None = None


class CaseIn(BaseModel):
    description: str = Field(min_length=3)
    result_key_ids: list[int] = []
    scheme_code: str | None = None
    round_label: str | None = None
    category: str | None = None
    subcategory: str | None = None
    root_cause: str | None = None
    patient_impact: str | None = None


class CaseUpdate(BaseModel):
    status: str | None = None
    category: str | None = None
    subcategory: str | None = None
    root_cause: str | None = None
    patient_impact: str | None = None
    owner: str | None = None
    due_date: date | None = None


class ActionIn(BaseModel):
    kind: str
    description: str = Field(min_length=3)
    owner: str
    due_date: date | None = None
    done: bool = False


class ActionDone(BaseModel):
    effective: bool | None = None


def _scheme_id(conn: psycopg.Connection[Any], code: str) -> int:
    return int(_one(conn, "SELECT id FROM scheme WHERE code = %s", (code,), "Programa")["id"])


@app.post("/api/resultados/{result_key_id}/comentarios", status_code=201)
def post_comment(conn: Conn, user: Tech, result_key_id: int, body: CommentIn) -> dict[str, int]:
    _one(conn, "SELECT id FROM result_key WHERE id = %s", (result_key_id,), "Resultado")
    cid = records.add_result_comment(
        conn,
        result_key_id=result_key_id,
        text=body.text,
        author=user.username,
        supersedes_id=body.supersedes_id,
        event_date=body.event_date,
    )
    return {"id": cid}


@app.post("/api/ocorrencias", status_code=201)
def post_round_event(conn: Conn, user: Tech, body: RoundEventIn) -> dict[str, int]:
    eid = records.record_round_event(
        conn,
        scheme_id=_scheme_id(conn, body.scheme_code),
        round_label=body.round_label,
        kind=body.kind,
        effect=body.effect,
        text=body.text,
        author=user.username,
        analyte_codes=body.analyte_codes,
    )
    return {"id": eid}


@app.post("/api/casos", status_code=201)
def post_case(conn: Conn, user: Tech, body: CaseIn) -> dict[str, int]:
    scheme_id = _scheme_id(conn, body.scheme_code) if body.scheme_code else None
    cid = records.open_case(
        conn,
        author=user.username,
        description=body.description,
        result_key_ids=body.result_key_ids,
        scheme_id=scheme_id,
        round_label=body.round_label,
        category=body.category,
        subcategory=body.subcategory,
    )
    records.update_case(
        conn,
        cid,
        actor=user.username,
        root_cause=body.root_cause,
        patient_impact=body.patient_impact,
    )
    return {"id": cid}


@app.patch("/api/casos/{case_id}")
def patch_case(conn: Conn, user: Tech, case_id: int, body: CaseUpdate) -> dict[str, int]:
    records.update_case(conn, case_id, actor=user.username, **body.model_dump())
    return {"id": case_id}


@app.post("/api/casos/{case_id}/accoes", status_code=201)
def post_action(conn: Conn, user: Tech, case_id: int, body: ActionIn) -> dict[str, int]:
    aid = records.add_action(
        conn,
        case_id,
        actor=user.username,
        kind=body.kind,
        description=body.description,
        owner=body.owner,
        due_date=body.due_date,
        done=body.done,
    )
    return {"id": aid}


@app.post("/api/accoes/{action_id}/concluir")
def post_action_done(conn: Conn, user: Tech, action_id: int, body: ActionDone) -> dict[str, int]:
    records.complete_action(conn, action_id, actor=user.username, effective=body.effective)
    return {"id": action_id}


class NoteIn(BaseModel):
    text: str = Field(min_length=3)
    event_date: date | None = None
    supersedes_id: int | None = None


@app.post("/api/casos/{case_id}/notas", status_code=201)
def post_case_note(conn: Conn, user: Tech, case_id: int, body: NoteIn) -> dict[str, int]:
    nid = records.add_case_note(
        conn,
        case_id,
        author=user.username,
        text=body.text,
        event_date=body.event_date,
        supersedes_id=body.supersedes_id,
    )
    return {"id": nid}


class FinalDecisionIn(BaseModel):
    outcome: str
    justification: str = Field(min_length=10)


@app.post("/api/resultados/{result_key_id}/decisao-final", status_code=201)
def post_final_decision(
    conn: Conn, user: Tech, result_key_id: int, body: FinalDecisionIn
) -> dict[str, int]:
    rid = records.record_final_decision(
        conn,
        result_key_id,
        outcome=body.outcome,
        justification=body.justification,
        reviewer=user.username,
    )
    return {"id": rid}


class ActionVerify(BaseModel):
    effective: bool


@app.post("/api/accoes/{action_id}/eficacia")
def post_action_verify(
    conn: Conn, user: Tech, action_id: int, body: ActionVerify
) -> dict[str, int]:
    records.verify_action(conn, action_id, actor=user.username, effective=body.effective)
    return {"id": action_id}


@app.post("/api/casos/{case_id}/fechar")
def post_close_case(conn: Conn, user: Tech, case_id: int) -> dict[str, int]:
    records.close_case(conn, case_id, actor=user.username)
    return {"id": case_id}


# ---------------------------------------------------------------------------------------------
# Sessão e utilizadores (contas locais)
# ---------------------------------------------------------------------------------------------
class LoginIn(BaseModel):
    username: str
    password: str


class PasswordChange(BaseModel):
    current_password: str
    new_password: str


class UserIn(BaseModel):
    username: str
    display_name: str
    password: str
    role: str


class UserUpdate(BaseModel):
    role: str | None = None
    active: bool | None = None
    display_name: str | None = None


def _cookie_secure() -> bool:
    return os.environ.get("AEQ_COOKIE_SECURE", "1") != "0"


@app.post("/api/sessao")
def post_login(conn: Conn, body: LoginIn, response: Response) -> dict[str, str]:
    out = auth.login(conn, body.username, body.password)
    if out is None:
        # Sem excepção: o registo da tentativa falhada fica confirmado na base.
        response.status_code = 401
        return {"detail": "Utilizador ou palavra-passe inválidos, ou conta bloqueada"}
    token, principal = out
    response.set_cookie(
        COOKIE,
        token,
        httponly=True,
        secure=_cookie_secure(),
        samesite="strict",
        max_age=int(auth.ABSOLUTE.total_seconds()),
        path="/",
    )
    return {
        "utilizador": principal.username,
        "nome": principal.display_name,
        "perfil": principal.role,
    }


@app.delete("/api/sessao", status_code=204)
def delete_login(
    conn: Conn, response: Response, aeq_sessao: Annotated[str | None, Cookie()] = None
) -> None:
    if aeq_sessao:
        auth.logout(conn, aeq_sessao)
    response.delete_cookie(COOKIE, path="/")


@app.post("/api/utilizador/palavra-passe", status_code=204)
def post_password(conn: Conn, user: Reader, body: PasswordChange) -> None:
    if not auth.verify_password(conn, user.user_id, body.current_password):
        raise HTTPException(403, "Palavra-passe actual incorrecta")
    auth.set_password(conn, user.user_id, new_password=body.new_password, actor=user.username)


@app.get("/api/utilizadores")
def users(conn: Conn, _: Admin) -> list[Any]:
    return _rows(
        conn,
        "SELECT id, username, display_name, role, active, created_at, created_by, "
        "password_changed_at, locked_until FROM app_user ORDER BY username",
    )


@app.post("/api/utilizadores", status_code=201)
def post_user(conn: Conn, admin: Admin, body: UserIn) -> dict[str, int]:
    uid = auth.create_user(
        conn,
        username=body.username,
        display_name=body.display_name,
        password=body.password,
        role=body.role,
        actor=admin.username,
    )
    return {"id": uid}


@app.patch("/api/utilizadores/{user_id}")
def patch_user(conn: Conn, admin: Admin, user_id: int, body: UserUpdate) -> dict[str, int]:
    if user_id == admin.user_id and (body.active is False or body.role not in (None, "admin")):
        raise HTTPException(422, "Não pode retirar a si próprio o acesso de administrador")
    auth.update_user(conn, user_id, actor=admin.username, **body.model_dump())
    return {"id": user_id}


# ---------------------------------------------------------------------------------------------
# Relatório mensal
# ---------------------------------------------------------------------------------------------
@app.get("/api/relatorio")
def monthly(
    conn: Conn,
    _: Reader,
    ano: int | None = None,
    programa: str | None = None,
    nao_avaliaveis: str = "fora",
    ano_referencia: int | None = None,
) -> list[Any]:
    if nao_avaliaveis not in report.UNASSESSED_POLICIES:
        raise HTTPException(422, "nao_avaliaveis deve ser fora, nao_conforme ou conforme")
    rows = report.monthly_report(
        conn,
        year=ano,
        scheme_code=programa,
        unassessed=nao_avaliaveis,
        reference_year=ano_referencia,
    )
    return [_plain(r.as_dict()) for r in rows]


@app.get("/api/relatorio.xlsx")
def monthly_xlsx(
    conn: Conn,
    user: Reader,
    ano: int | None = None,
    programa: str | None = None,
    nao_avaliaveis: str = "fora",
    ano_referencia: int | None = None,
) -> RawResponse:
    if nao_avaliaveis not in report.UNASSESSED_POLICIES:
        raise HTTPException(422, "nao_avaliaveis deve ser fora, nao_conforme ou conforme")
    rows = report.monthly_report(
        conn,
        year=ano,
        scheme_code=programa,
        unassessed=nao_avaliaveis,
        reference_year=ano_referencia,
    )
    data = report.report_xlsx(rows, unassessed=nao_avaliaveis, generated_by=user.username)
    name = f"relatorio_aeq_{ano or 'todos'}.xlsx"
    return RawResponse(
        data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


# ---------------------------------------------------------------------------------------------
# Relatório por período / comprovativo por analito (primeira página normalizada, 18/12/2026)
# ---------------------------------------------------------------------------------------------
def _period_report(
    conn: Conn,
    _: Reader,
    desde: date,
    ate: date,
    programa: Annotated[list[str] | None, Query()] = None,
    analito: Annotated[list[int] | None, Query()] = None,
    equipamento: Annotated[list[str] | None, Query()] = None,
    comentario: Annotated[list[int] | None, Query()] = None,
    finalidade: str | None = None,
    destinatario: str | None = None,
    responsavel: str | None = None,
) -> dict[str, Any]:
    """Parâmetros e cálculo comuns ao ecrã, ao PDF e ao Excel."""
    try:
        return preport.period_report(
            conn,
            date_from=desde,
            date_to=ate,
            scheme_codes=programa,
            analyte_codes=analito,
            equipment=equipamento,
            comment_ids=comentario,
            purpose=finalidade,
            recipient=destinatario,
            responsible=responsavel,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


PeriodRep = Annotated[dict[str, Any], Depends(_period_report)]


def _report_filename(rep: dict[str, Any], ext: str) -> str:
    s = rep["resumo"]
    kind = "comprovativo_aeq" if preport_export.is_certificate(rep) else "relatorio_aeq"
    return f"{kind}_{s['desde']}_{s['ate']}.{ext}"


@app.get("/api/analitos-com-resultados")
def analytes_with_results(conn: Conn, _: Reader) -> list[Any]:
    """Analitos com resultados importados (selector do comprovativo por analito)."""
    return _rows(
        conn,
        "SELECT a.code, a.name, array_agg(DISTINCT s.code ORDER BY s.code) AS programas "
        "FROM result_key rk JOIN analyte a ON a.code = rk.analyte_code "
        "JOIN scheme s ON s.id = rk.scheme_id GROUP BY a.code, a.name ORDER BY a.name",
    )


@app.get("/api/equipamentos-com-resultados")
def equipment_with_results(conn: Conn, _: Reader) -> list[Any]:
    """Equipamentos com resultados importados (filtro do comprovativo)."""
    return preport.equipment_options(conn)


@app.get("/api/pesquisa-analitos")
def analyte_search_index(conn: Conn, _: Reader) -> dict[str, Any]:
    """Índice da pesquisa do cabeçalho: analitos com resultados e inscritos sem resultados."""
    return analyte_search.search_index(conn)


@app.get("/api/relatorio-periodo")
def period_report_json(rep: PeriodRep) -> Any:
    return _plain(
        {
            **rep,
            "primeira_pagina": preport_export.detail_lines(rep),
            "destaque": preport_export.focus_items(rep),
            "indicadores": [
                {"titulo": t, "itens": i, "alerta": a} for t, i, a in preport_export.kpi_groups(rep)
            ],
            "titulo": preport_export.title_of(rep),
            "nota": preport_export.exclusion_note(rep),
        }
    )


@app.get("/api/relatorio-periodo.pdf")
def period_report_pdf(rep: PeriodRep, user: Reader) -> RawResponse:
    return RawResponse(
        preport_export.to_pdf(rep, generated_by=user.username),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{_report_filename(rep, "pdf")}"'},
    )


@app.get("/api/relatorio-periodo.xlsx")
def period_report_xlsx(rep: PeriodRep, user: Reader) -> RawResponse:
    return RawResponse(
        preport_export.to_xlsx(rep, generated_by=user.username),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{_report_filename(rep, "xlsx")}"'},
    )


# ---------------------------------------------------------------------------------------------
# Relatório mensal (desenho aprovado a 20/12/2026) e características das amostras
# ---------------------------------------------------------------------------------------------
@app.get("/api/relatorio-mensal/meses")
def month_report_months(conn: Conn, _: Reader) -> list[Any]:
    """Meses com ensaios tratados (seletor do ecrã)."""
    return list(mreport.months_with_data(conn))


def _month_report(
    conn: psycopg.Connection[Any], ano: int, mes: int, responsavel: str | None
) -> dict[str, Any]:
    try:
        return mreport.month_report(conn, year=ano, month=mes, responsible=responsavel)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/relatorio-mensal")
def month_report_json(
    conn: Conn, _: Reader, ano: int, mes: int, responsavel: str | None = None
) -> Any:
    rep = _month_report(conn, ano, mes, responsavel)
    return _plain(
        {**rep, "indicadores": mreport_export.kpis(rep), "nota": mreport_export.counting_note(rep)}
    )


def _month_disposition(ano: int, mes: int, ext: str) -> str:
    return f'attachment; filename="relatorio_mensal_aeq_{ano}-{mes:02d}.{ext}"'


@app.get("/api/relatorio-mensal.pdf")
def month_report_pdf(
    conn: Conn, user: Reader, ano: int, mes: int, responsavel: str | None = None
) -> RawResponse:
    rep = _month_report(conn, ano, mes, responsavel)
    return RawResponse(
        mreport_export.to_pdf(rep, generated_by=user.username),
        media_type="application/pdf",
        headers={"Content-Disposition": _month_disposition(ano, mes, "pdf")},
    )


@app.get("/api/relatorio-mensal.xlsx")
def month_report_xlsx(
    conn: Conn, user: Reader, ano: int, mes: int, responsavel: str | None = None
) -> RawResponse:
    rep = _month_report(conn, ano, mes, responsavel)
    return RawResponse(
        mreport_export.to_xlsx(rep, generated_by=user.username),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": _month_disposition(ano, mes, "xlsx")},
    )


@app.get("/api/amostras/caracteristicas")
def sample_info_get(conn: Conn, _: Reader, programa: str, ronda: str) -> list[Any]:
    """Características vigentes das amostras de uma ronda."""
    return list(_plain(list(sample_info.current(conn, programa, ronda).values())))


class SampleInfoIn(BaseModel):
    programa: str = Field(min_length=1)
    ronda: str = Field(min_length=1)
    amostra: str = Field(min_length=1)
    caracteristicas: str = Field(min_length=3, max_length=2000)


@app.post("/api/amostras/caracteristicas", status_code=201)
def sample_info_post(conn: Conn, user: Tech, body: SampleInfoIn) -> dict[str, Any]:
    sid = sample_info.record(
        conn,
        scheme_code=body.programa,
        round_label=body.ronda,
        sample_label=body.amostra,
        description=body.caracteristicas,
        source="manual",
        author=user.username,
    )
    return {"id": sid, "alterado": sid is not None}


def _performance(
    conn: psycopg.Connection[Any],
    desde: date,
    ate: date,
    dimensao: str,
    programa: list[str] | None,
) -> dict[str, Any]:
    try:
        return perf_service.performance(
            conn, date_from=desde, date_to=ate, dimension=dimensao, scheme_codes=programa
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/desempenho")
def performance_json(
    conn: Conn,
    _: Reader,
    desde: date,
    ate: date,
    dimensao: str = "analito",
    programa: Annotated[list[str] | None, Query()] = None,
) -> Any:
    """Pareto de falhas do método com taxa, IC de Wilson, |BIAS|/ETa e anos lado a lado."""
    return _plain(_performance(conn, desde, ate, dimensao, programa))


@app.get("/api/desempenho.xlsx")
def performance_xlsx(
    conn: Conn,
    user: Reader,
    desde: date,
    ate: date,
    dimensao: str = "analito",
    programa: Annotated[list[str] | None, Query()] = None,
) -> RawResponse:
    rep = _performance(conn, desde, ate, dimensao, programa)
    name = f"desempenho_{dimensao}_{desde:%Y%m%d}_{ate:%Y%m%d}.xlsx"
    return RawResponse(
        perf_service.to_xlsx(rep, generated_by=user.username),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@app.get("/api/mapa-calor/global")
def heatmap_global(
    conn: Conn,
    _: Reader,
    desde: date,
    ate: date,
    programa: Annotated[list[str] | None, Query()] = None,
) -> Any:
    """Mapa de calor: subárea > analito × equipamento (mesma contagem do Pareto)."""
    try:
        return _plain(heatmap.global_map(conn, date_from=desde, date_to=ate, scheme_codes=programa))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/mapa-calor/anual")
def heatmap_annual(conn: Conn, _: Reader, ensaio: str | None = None) -> Any:
    """Mapa de calor: analito × ano de referência, para um ensaio."""
    try:
        return _plain(heatmap.annual_map(conn, trial=ensaio))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _sigma(
    conn: psycopg.Connection[Any], desde: date, ate: date, programa: list[str] | None
) -> dict[str, Any]:
    try:
        return sigma_report.sigma_report(conn, date_from=desde, date_to=ate, scheme_codes=programa)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/sigma")
def sigma_json(
    conn: Conn,
    _: Reader,
    desde: date,
    ate: date,
    programa: Annotated[list[str] | None, Query()] = None,
) -> Any:
    """Sigma AEQ por falhas do método, global e por subárea (nunca por analito/equipamento)."""
    rep = _sigma(conn, desde, ate, programa)
    return _plain({**rep, "resumo_texto": sigma_report.summary_text(rep)})


@app.get("/api/sigma.csv")
def sigma_csv(
    conn: Conn,
    _: Reader,
    desde: date,
    ate: date,
    programa: Annotated[list[str] | None, Query()] = None,
) -> RawResponse:
    rep = _sigma(conn, desde, ate, programa)
    name = f"sigma_aeq_{desde:%Y%m%d}_{ate:%Y%m%d}.csv"
    return RawResponse(
        sigma_report.to_csv(rep),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@app.get("/api/sigma.xlsx")
def sigma_xlsx(
    conn: Conn,
    user: Reader,
    desde: date,
    ate: date,
    programa: Annotated[list[str] | None, Query()] = None,
) -> RawResponse:
    rep = _sigma(conn, desde, ate, programa)
    name = f"sigma_aeq_{desde:%Y%m%d}_{ate:%Y%m%d}.xlsx"
    return RawResponse(
        sigma_report.to_xlsx(rep, generated_by=user.username),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


class TreatmentIn(BaseModel):
    scheme_code: str
    round_label: str
    treated_on: date
    reference_year: int | None = None
    note: str | None = None


@app.get("/api/datas-tratamento")
def get_treatment_dates(conn: Conn, _: Reader) -> list[Any]:
    return [
        _plain({**r, "treated_on": r["treated_on"].isoformat() if r["treated_on"] else None})
        for r in report.treatment_dates(conn)
    ]


@app.post("/api/datas-tratamento", status_code=201)
def post_treatment_date(conn: Conn, user: Tech, body: TreatmentIn) -> dict[str, str]:
    try:
        report.set_treatment_date(
            conn,
            scheme_id=_scheme_id(conn, body.scheme_code),
            round_label=body.round_label,
            treated_on=body.treated_on,
            reference_year=body.reference_year,
            note=body.note,
            actor=user.username,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"estado": "registado"}
