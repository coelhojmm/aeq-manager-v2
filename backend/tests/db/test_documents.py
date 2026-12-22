"""«Ver original»: arquivo de PDFs, verificação do SHA-256 e acesso com sessão."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient
from lq_synth import make_file, page, report

from aeq.api.app import app
from aeq.api.deps import get_conn
from aeq.services.documents import archive_originals, check_archive, relative_path
from aeq.services.evaluator import evaluate_current
from aeq.services.importer import import_labquality_pdf

CONFIG = Path(__file__).resolve().parents[3] / "config"
H = {"X-AEQ-Utilizador": "JC"}
DATA = b"%PDF-1.4 original"
SHA = hashlib.sha256(DATA).hexdigest()


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("AEQ_AUTH_MODE", "dev")
    monkeypatch.setenv("AEQ_STORAGE_DIR", str(tmp_path / "arquivo"))
    return tmp_path / "arquivo"


@pytest.fixture
def client(conn: psycopg.Connection[Any], store: Path, tmp_path: Path) -> Iterator[TestClient]:
    import_labquality_pdf(
        conn,
        make_file(tmp_path, "Lípidos 01.pdf", DATA),
        storage_dir=store,
        actor="t",
        report=report([page("S-Chol", [("S001", "5.00", "5.10")])]),
    )
    evaluate_current(
        conn,
        criteria_path=CONFIG / "criterios_desempenho_2026-12-15.csv",
        eta_path=CONFIG / "eta" / "eta_limites_2026-12-15.csv",
        actor="t",
    )

    def _conn() -> Iterator[psycopg.Connection[Any]]:
        yield conn

    app.dependency_overrides[get_conn] = _conn
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def _origin(client: TestClient) -> dict[str, Any]:
    key = client.get("/api/resultados", headers=H).json()[0]["result_key_id"]
    origin: dict[str, Any] = client.get(f"/api/resultados/{key}", headers=H).json()["origem"]
    return origin


def _alter(store: Path) -> None:
    f = store / relative_path(SHA)
    f.chmod(0o644)
    f.write_bytes(b"outro")


def test_detalhe_e_pdf_original(client: TestClient, store: Path) -> None:
    o = _origin(client)
    assert (o["nome"], o["sha256"], o["estado"]) == ("Lípidos 01.pdf", SHA, "disponivel")
    assert o["pagina"] >= 1
    r = client.get(f"/api/documentos/{o['document_id']}/pdf", headers=H)
    assert r.status_code == 200 and r.content == DATA
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"] == "inline; filename*=UTF-8''L%C3%ADpidos%2001.pdf"
    assert "no-store" in r.headers["cache-control"]
    assert (store / relative_path(SHA)).stat().st_mode & 0o222 == 0  # só de leitura


def test_sem_sessao_nao_ha_pdf(client: TestClient) -> None:
    doc = _origin(client)["document_id"]
    assert client.get(f"/api/documentos/{doc}/pdf").status_code == 401
    assert client.get("/api/documentos/999999/pdf", headers=H).status_code == 404


def test_pdf_alterado_nunca_e_servido(client: TestClient, store: Path) -> None:
    _alter(store)
    o = _origin(client)
    assert o["estado"] == "alterado"
    assert client.get(f"/api/documentos/{o['document_id']}/pdf", headers=H).status_code == 409


def test_pdf_em_falta(client: TestClient, store: Path) -> None:
    (store / relative_path(SHA)).unlink()
    o = _origin(client)
    assert o["estado"] == "em_falta"
    assert client.get(f"/api/documentos/{o['document_id']}/pdf", headers=H).status_code == 404


def test_referencia_interna_sem_caminho_absoluto(
    client: TestClient, conn: psycopg.Connection[Any]
) -> None:
    row = conn.execute("SELECT storage_uri FROM document").fetchone()
    assert row == (f"arquivo:{SHA[:2]}/{SHA}.pdf",)


@pytest.mark.parametrize("damage", ["falta", "alterado"])
def test_arquivar_completa_e_repara_so_o_que_conhece(
    client: TestClient, conn: psycopg.Connection[Any], store: Path, tmp_path: Path, damage: str
) -> None:
    if damage == "falta":
        (store / relative_path(SHA)).unlink()
    else:
        _alter(store)
    good = make_file(tmp_path, "nome qualquer.pdf", DATA)
    other = make_file(tmp_path, "outro.pdf", b"nada a ver")
    out = archive_originals(conn, [good, other], storage=store, actor="JC")
    assert [o.status for o in out] == ["arquivado", "desconhecido"]
    assert [e.state for e in check_archive(conn, store)] == ["disponivel"]
    assert len([p for p in store.rglob("*") if p.is_file()]) == 1
    again = archive_originals(conn, [good], storage=store, actor="JC")
    assert again[0].status == "ja_existia"
    n = conn.execute("SELECT count(*) FROM audit_log WHERE action='arquivar_original'").fetchone()
    assert n == (1,)
