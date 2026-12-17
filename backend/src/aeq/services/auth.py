"""Contas locais: utilizadores, palavras-passe e sessões.

Referência principal: NIST SP 800-63B-4 (2025), secção 3.1.1 (palavras-passe):
* comprimento mínimo 15 quando a palavra-passe é o único factor (configurável por
  ``AEQ_MIN_PASSWORD``); sem regras de composição; sem expiração periódica forçada;
* recusar palavras-passe comuns ou derivadas do nome do utilizador;
* limitar tentativas falhadas (aqui: 5 falhas seguidas → bloqueio de 15 minutos).

Hash: Argon2id (argon2-cffi, parâmetros por omissão da biblioteca, recomendados pela
RFC 9106). Sessões: token aleatório de 256 bits; a base guarda só o SHA-256.
Expiração: 30 min de inactividade, 12 h no máximo (configuráveis).
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import re
import secrets
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

import psycopg
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from psycopg.types.json import Jsonb

ROLES = ("leitura", "tecnico", "admin")
ROLE_RANK = {r: i for i, r in enumerate(ROLES)}
MAX_FAILED = 5
LOCK_MINUTES = 15
IDLE = timedelta(minutes=int(os.environ.get("AEQ_SESSION_IDLE_MIN", "30")))
ABSOLUTE = timedelta(hours=int(os.environ.get("AEQ_SESSION_MAX_H", "12")))

# Lista mínima de palavras-passe comuns (a completar com uma lista pública maior, ex.:
# as mais frequentes em fugas conhecidas, antes de produção).
COMMON = frozenset(
    {
        "password",
        "passwordpassword",
        "123456789012345",
        "qwertyuiopasdfg",
        "palavrapasse",
        "palavrapassesegura",
        "laboratorio",
        "laboratorioclinico",
        "aeqmanager",
    }
)

_hasher = PasswordHasher()
# Hash de referência para gastar o mesmo tempo quando o utilizador não existe
# (não revelar, pelo tempo de resposta, que nomes de utilizador existem).
_DUMMY = _hasher.hash(secrets.token_urlsafe(24))


class AuthError(ValueError):
    """Erro de autenticação ou de pedido (mensagem segura para o utilizador)."""


@dataclass(frozen=True)
class Principal:
    user_id: int
    username: str
    display_name: str
    role: str

    def has(self, role: str) -> bool:
        return ROLE_RANK[self.role] >= ROLE_RANK[role]


def min_password_length() -> int:
    return int(os.environ.get("AEQ_MIN_PASSWORD", "15"))


def check_password_policy(password: str, username: str) -> None:
    if len(password) < min_password_length():
        raise AuthError(f"A palavra-passe tem de ter pelo menos {min_password_length()} caracteres")
    norm = re.sub(r"\s+", "", password.lower())
    if norm in COMMON or len(set(norm)) < 4:
        raise AuthError("Palavra-passe demasiado comum ou repetitiva")
    if username.lower() in norm:
        raise AuthError("A palavra-passe não pode conter o nome de utilizador")


def _audit(
    conn: psycopg.Connection[Any], actor: str, action: str, uid: int | str, **d: Any
) -> None:
    conn.execute(
        "INSERT INTO audit_log (actor, action, entity, entity_id, details) "
        "VALUES (%s,%s,'app_user',%s,%s)",
        (actor, action, str(uid), Jsonb(d)),
    )


def create_user(
    conn: psycopg.Connection[Any],
    *,
    username: str,
    display_name: str,
    password: str,
    role: str,
    actor: str,
) -> int:
    username = username.strip().lower()
    if role not in ROLES:
        raise AuthError(f"Perfil inválido: {role}")
    if not re.fullmatch(r"[a-z0-9._-]{2,40}", username):
        raise AuthError("Nome de utilizador: 2–40 caracteres a-z, 0-9, ponto, hífen ou _")
    if conn.execute("SELECT 1 FROM app_user WHERE username=%s", (username,)).fetchone():
        raise AuthError("Nome de utilizador já existe")
    check_password_policy(password, username)
    row = conn.execute(
        "INSERT INTO app_user (username, display_name, password_hash, role, created_by) "
        "VALUES (%s,%s,%s,%s,%s) RETURNING id",
        (username, display_name.strip(), _hasher.hash(password), role, actor),
    ).fetchone()
    assert row is not None
    _audit(conn, actor, "criar_utilizador", row[0], username=username, role=role)
    return int(row[0])


def update_user(
    conn: psycopg.Connection[Any],
    user_id: int,
    *,
    actor: str,
    role: str | None = None,
    active: bool | None = None,
    display_name: str | None = None,
) -> None:
    if role is not None and role not in ROLES:
        raise AuthError(f"Perfil inválido: {role}")
    if not conn.execute("SELECT 1 FROM app_user WHERE id=%s", (user_id,)).fetchone():
        raise AuthError("Utilizador não existe")
    changes = {
        k: v
        for k, v in {"role": role, "active": active, "display_name": display_name}.items()
        if v is not None
    }
    if not changes:
        return
    sets = ", ".join(f"{k}=%s" for k in changes)
    conn.execute(f"UPDATE app_user SET {sets} WHERE id=%s", (*changes.values(), user_id))
    if active is False or role is not None:  # sessões abertas deixam de valer
        conn.execute(
            "UPDATE app_session SET revoked_at=now() WHERE user_id=%s AND revoked_at IS NULL",
            (user_id,),
        )
    _audit(conn, actor, "actualizar_utilizador", user_id, **{k: str(v) for k, v in changes.items()})


def set_password(
    conn: psycopg.Connection[Any], user_id: int, *, new_password: str, actor: str
) -> None:
    row = conn.execute("SELECT username FROM app_user WHERE id=%s", (user_id,)).fetchone()
    if row is None:
        raise AuthError("Utilizador não existe")
    check_password_policy(new_password, row[0])
    conn.execute(
        "UPDATE app_user SET password_hash=%s, password_changed_at=now(), failed_attempts=0, "
        "locked_until=NULL WHERE id=%s",
        (_hasher.hash(new_password), user_id),
    )
    conn.execute(
        "UPDATE app_session SET revoked_at=now() WHERE user_id=%s AND revoked_at IS NULL",
        (user_id,),
    )
    _audit(conn, actor, "alterar_palavra_passe", user_id)


def login(
    conn: psycopg.Connection[Any], username: str, password: str
) -> tuple[str, Principal] | None:
    """Valida credenciais e abre sessão. Devolve (token em claro, principal) ou None.

    Não lança excepção numa falha, para que o registo da falha (contador de tentativas e
    auditoria) seja confirmado na base. O chamador responde sempre com a mesma mensagem,
    exista ou não o utilizador.
    """
    username = username.strip().lower()
    row = conn.execute(
        "SELECT id, display_name, password_hash, role, active, "
        "locked_until IS NOT NULL AND locked_until > now() "
        "FROM app_user WHERE username=%s FOR UPDATE",
        (username,),
    ).fetchone()
    if row is None:
        with contextlib.suppress(VerificationError):
            _hasher.verify(_DUMMY, password)
        _audit(conn, username or "?", "login_falhado", "?", motivo="utilizador desconhecido")
        return None
    uid, name, pw_hash, role, active, locked = row
    ok = False
    try:
        ok = _hasher.verify(pw_hash, password)
    except (VerificationError, InvalidHashError):
        ok = False
    if not ok or not active or locked:
        if not ok:
            conn.execute(
                "UPDATE app_user SET failed_attempts = failed_attempts + 1, "
                "locked_until = CASE WHEN failed_attempts + 1 >= %s "
                "THEN now() + make_interval(mins => %s) ELSE locked_until END WHERE id=%s",
                (MAX_FAILED, LOCK_MINUTES, uid),
            )
        motivo = "inactivo" if not active else "bloqueado" if locked else "palavra-passe"
        _audit(conn, username, "login_falhado", uid, motivo=motivo)
        return None
    if _hasher.check_needs_rehash(pw_hash):
        conn.execute(
            "UPDATE app_user SET password_hash=%s WHERE id=%s", (_hasher.hash(password), uid)
        )
    conn.execute("UPDATE app_user SET failed_attempts=0, locked_until=NULL WHERE id=%s", (uid,))
    token = secrets.token_urlsafe(32)
    conn.execute(
        "INSERT INTO app_session (token_sha256, user_id, expires_at) VALUES (%s,%s,now() + %s)",
        (_digest(token), uid, ABSOLUTE),
    )
    _audit(conn, username, "login", uid)
    return token, Principal(int(uid), username, name, role)


def verify_password(conn: psycopg.Connection[Any], user_id: int, password: str) -> bool:
    """Confirma a palavra-passe de um utilizador já autenticado (sem abrir sessão)."""
    row = conn.execute("SELECT password_hash FROM app_user WHERE id=%s", (user_id,)).fetchone()
    if row is None:
        return False
    try:
        return bool(_hasher.verify(row[0], password))
    except (VerificationError, InvalidHashError):
        return False


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def session_principal(conn: psycopg.Connection[Any], token: str) -> Principal | None:
    """Principal da sessão, se válida (renova a marca de actividade); senão None."""
    row = conn.execute(
        "UPDATE app_session s SET last_seen_at=now() FROM app_user u "
        "WHERE s.token_sha256=%s AND u.id=s.user_id AND s.revoked_at IS NULL "
        "AND s.expires_at > now() AND s.last_seen_at > now() - %s AND u.active "
        "RETURNING u.id, u.username, u.display_name, u.role",
        (_digest(token), IDLE),
    ).fetchone()
    return None if row is None else Principal(int(row[0]), row[1], row[2], row[3])


def logout(conn: psycopg.Connection[Any], token: str) -> None:
    conn.execute(
        "UPDATE app_session SET revoked_at=now() WHERE token_sha256=%s AND revoked_at IS NULL",
        (_digest(token),),
    )
