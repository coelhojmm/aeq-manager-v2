"""Dependências partilhadas: ligação à base e identificação de quem faz o pedido.

Autenticação: AINDA NÃO DECIDIDA (institucional/OIDC, a definir com o laboratório). Para já
existe apenas o modo de desenvolvimento, activado explicitamente com ``AEQ_AUTH_MODE=dev``:
o utilizador declara-se no cabeçalho ``X-AEQ-Utilizador``. Sem esse modo, a API recusa todos
os pedidos (503) — nunca fica aberta por omissão.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Annotated, Any

import psycopg
from fastapi import Depends, Header, HTTPException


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


def current_user(
    x_aeq_utilizador: Annotated[str | None, Header()] = None,
) -> str:
    if os.environ.get("AEQ_AUTH_MODE") != "dev":
        raise HTTPException(
            503, "Autenticação por configurar: defina AEQ_AUTH_MODE=dev só em desenvolvimento"
        )
    name = (x_aeq_utilizador or "").strip()
    if len(name) < 2:
        raise HTTPException(401, "Indique o utilizador no cabeçalho X-AEQ-Utilizador")
    return name


Conn = Annotated[psycopg.Connection[Any], Depends(get_conn)]
User = Annotated[str, Depends(current_user)]
