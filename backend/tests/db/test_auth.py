"""Contas locais: política de palavras-passe, bloqueio, sessões e perfis na API."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient

from aeq.api.app import app
from aeq.api.deps import get_conn
from aeq.services import auth

PW = "cavalo correcto bateria agrafo"  # 30 caracteres, sem composição forçada


def _user(conn: psycopg.Connection[Any], name: str, role: str) -> int:
    return auth.create_user(
        conn, username=name, display_name=name.title(), password=PW, role=role, actor="setup"
    )


@pytest.fixture
def client(conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.delenv("AEQ_AUTH_MODE", raising=False)
    monkeypatch.setenv("AEQ_COOKIE_SECURE", "0")  # TestClient usa http://

    def _conn() -> Iterator[psycopg.Connection[Any]]:
        yield conn

    app.dependency_overrides[get_conn] = _conn
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize(
    ("pw", "msg"),
    [
        ("curta", "pelo menos 15"),
        ("aaaaaaaaaaaaaaaaaaaa", "comum ou repetitiva"),
        ("passwordpassword", "comum"),
        ("maria.silva-e-a-sua-casa", "nome de utilizador"),
    ],
)
def test_politica_palavra_passe(conn: psycopg.Connection[Any], pw: str, msg: str) -> None:
    with pytest.raises(auth.AuthError, match=msg):
        auth.create_user(
            conn,
            username="maria.silva",
            display_name="Maria",
            password=pw,
            role="leitura",
            actor="t",
        )


def test_hash_argon2_e_sem_apagar(conn: psycopg.Connection[Any]) -> None:
    uid = _user(conn, "ana", "leitura")
    h = conn.execute("SELECT password_hash FROM app_user WHERE id=%s", (uid,)).fetchone()
    assert h is not None and h[0].startswith("$argon2id$") and PW not in h[0]
    with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
        conn.execute("DELETE FROM app_user WHERE id=%s", (uid,))


def test_bloqueio_apos_5_falhas(conn: psycopg.Connection[Any]) -> None:
    _user(conn, "rui", "tecnico")
    for _ in range(5):
        assert auth.login(conn, "rui", "errada errada errada") is None
    assert auth.login(conn, "rui", PW) is None  # bloqueado, mesmo com a palavra-passe certa
    fails = conn.execute("SELECT count(*) FROM audit_log WHERE action='login_falhado'").fetchone()
    assert fails == (6,)
    assert auth.login(conn, "ninguem", PW) is None


def test_sessao_token_so_em_hash_e_logout(conn: psycopg.Connection[Any]) -> None:
    _user(conn, "eva", "admin")
    out = auth.login(conn, "EVA", PW)
    assert out is not None
    token, principal = out
    assert principal.role == "admin"
    stored = conn.execute("SELECT token_sha256 FROM app_session").fetchone()
    assert stored is not None and token not in stored[0]
    assert auth.session_principal(conn, token) == principal
    auth.logout(conn, token)
    assert auth.session_principal(conn, token) is None


def test_desactivar_revoga_sessoes(conn: psycopg.Connection[Any]) -> None:
    uid = _user(conn, "teo", "tecnico")
    out = auth.login(conn, "teo", PW)
    assert out is not None
    auth.update_user(conn, uid, actor="admin", active=False)
    assert auth.session_principal(conn, out[0]) is None
    assert auth.login(conn, "teo", PW) is None


def test_api_login_cookie_e_perfis(conn: psycopg.Connection[Any], client: TestClient) -> None:
    _user(conn, "leitor", "leitura")
    _user(conn, "chefe", "admin")
    assert client.get("/api/programas").status_code == 401
    bad = client.post("/api/sessao", json={"username": "leitor", "password": "x" * 20})
    assert bad.status_code == 401

    r = client.post("/api/sessao", json={"username": "leitor", "password": PW})
    assert r.status_code == 200 and r.json()["perfil"] == "leitura"
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert client.get("/api/utilizador").json()["utilizador"] == "leitor"
    assert client.get("/api/programas").status_code == 200
    # Leitura não escreve nem gere utilizadores.
    assert (
        client.post("/api/casos", json={"description": "x" * 5, "scheme_code": "L2"}).status_code
        == 403
    )
    assert client.get("/api/utilizadores").status_code == 403
    assert client.delete("/api/sessao").status_code == 204
    assert client.get("/api/programas").status_code == 401

    client.post("/api/sessao", json={"username": "chefe", "password": PW})
    new = client.post(
        "/api/utilizadores",
        json={"username": "nova", "display_name": "Nova", "password": PW + " x", "role": "tecnico"},
    )
    assert new.status_code == 201
    me = client.get("/api/utilizadores").json()
    chefe = next(u for u in me if u["username"] == "chefe")
    assert "password_hash" not in chefe
    assert (
        client.patch(f"/api/utilizadores/{chefe['id']}", json={"active": False}).status_code == 422
    )


def test_api_mudar_palavra_passe(conn: psycopg.Connection[Any], client: TestClient) -> None:
    _user(conn, "zoe", "tecnico")
    client.post("/api/sessao", json={"username": "zoe", "password": PW})
    wrong = client.post(
        "/api/utilizador/palavra-passe",
        json={"current_password": "nao e esta nao", "new_password": PW + "!"},
    )
    assert wrong.status_code == 403
    ok = client.post(
        "/api/utilizador/palavra-passe",
        json={"current_password": PW, "new_password": "outra frase longa e nova"},
    )
    assert ok.status_code == 204
    # Mudar a palavra-passe termina as sessões abertas.
    assert client.get("/api/programas").status_code == 401
    assert auth.login(conn, "zoe", "outra frase longa e nova") is not None
