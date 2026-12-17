"""Dependências partilhadas: ligação à base e utilizador autenticado.

Autenticação (decisão de 15/12/2026): contas locais da app. O navegador recebe um cookie de
sessão ``aeq_sessao`` (HttpOnly, SameSite=Strict, Secure salvo ``AEQ_COOKIE_SECURE=0`` em
desenvolvimento local sem HTTPS).

Modo de desenvolvimento/testes, só com ``AEQ_AUTH_MODE=dev`` explícito: o utilizador
declara-se no cabeçalho ``X-AEQ-Utilizador`` e tem perfil de administrador. NUNCA activar
em produção.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from typing import Annotated, Any

import psycopg
from fastapi import Cookie, Depends, Header, HTTPException

from aeq.services.auth import Principal, session_principal

COOKIE = "aeq_sessao"


def database_url() -> str:
    url = os.environ.get("AEQ_DATABASE_URL", "")
    if not url:
        raise HTTPException(503, "Base de dados não configurada (AEQ_DATABASE_URL)")
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def get_conn() -> Iterator[psycopg.Connection[Any]]:
    """Uma transacção por pedido: confirmada se o pedido correr bem, revertida se falhar."""
    with psycopg.connect(database_url()) as conn:
        conn.execute("SET search_path TO aeq")
        yield conn


Conn = Annotated[psycopg.Connection[Any], Depends(get_conn)]


def current_user(
    conn: Conn,
    aeq_sessao: Annotated[str | None, Cookie()] = None,
    x_aeq_utilizador: Annotated[str | None, Header()] = None,
) -> Principal:
    if os.environ.get("AEQ_AUTH_MODE") == "dev" and x_aeq_utilizador:
        name = x_aeq_utilizador.strip()
        if len(name) >= 2:
            return Principal(0, name, name, "admin")
    if aeq_sessao:
        principal = session_principal(conn, aeq_sessao)
        if principal is not None:
            return principal
    raise HTTPException(401, "Sessão inválida ou expirada: inicie sessão")


def require(role: str) -> Callable[..., Principal]:
    def _dep(user: Annotated[Principal, Depends(current_user)]) -> Principal:
        if not user.has(role):
            raise HTTPException(403, f"Requer perfil '{role}' ou superior")
        return user

    return _dep


Reader = Annotated[Principal, Depends(current_user)]
Tech = Annotated[Principal, Depends(require("tecnico"))]
Admin = Annotated[Principal, Depends(require("admin"))]
