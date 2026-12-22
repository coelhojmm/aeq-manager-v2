"""Arquivo dos PDFs originais: localizar, verificar e completar.

Regras (pedido de José Coelho, 22/12/2026: «ver os originais» numa auditoria):
* O ficheiro é encontrado pelo SHA-256 dentro de ``AEQ_STORAGE_DIR``
  (``ab/abcd….pdf``), nunca por um caminho absoluto. ``document.storage_uri`` é só histórico:
  o arquivo pode mudar de computador ou passar para um servidor sem alterar a base.
* A impressão digital é recalculada sempre que o PDF é servido. Um ficheiro alterado nunca é
  mostrado como se fosse o original.
* Só entra no arquivo o PDF cujo SHA-256 já está registado na base (``archive_originals``).
"""

from __future__ import annotations

import hashlib
import os
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import psycopg

State = Literal["disponivel", "em_falta", "alterado"]


def storage_dir() -> Path:
    return Path(os.environ.get("AEQ_STORAGE_DIR", "data/documentos"))


def relative_path(sha: str) -> Path:
    return Path(sha[:2]) / f"{sha}.pdf"


def read_original(sha: str, storage: Path) -> tuple[State, bytes | None]:
    """Lê e verifica o PDF. Os bytes só são devolvidos se forem exactamente os importados."""
    try:
        data = (storage / relative_path(sha)).read_bytes()
    except FileNotFoundError:
        return "em_falta", None
    if hashlib.sha256(data).hexdigest() != sha:
        return "alterado", None
    return "disponivel", data


def store_original(data: bytes, storage: Path) -> Path:
    """Guarda o PDF, só de leitura, com o nome dado pelo conteúdo.

    Idempotente; se a cópia arquivada estiver alterada, é substituída pelo original.
    """
    sha = hashlib.sha256(data).hexdigest()
    dest = storage / relative_path(sha)
    if read_original(sha, storage)[0] == "disponivel":
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    # Nome temporário único: duas importações simultâneas não se atropelam.
    fd, tmp = tempfile.mkstemp(dir=dest.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, 0o444)
        os.replace(tmp, dest)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return dest


@dataclass(frozen=True)
class ArchiveEntry:
    document_id: int
    name: str
    scheme_code: str | None
    round_label: str | None
    sha256: str
    state: State


def check_archive(conn: psycopg.Connection[Any], storage: Path) -> list[ArchiveEntry]:
    """Estado do PDF original de cada documento importado (só leitura)."""
    rows = conn.execute(
        "SELECT d.id, d.original_name, s.code, d.round_label, d.sha256 "
        "FROM document d LEFT JOIN scheme s ON s.id = d.scheme_id ORDER BY d.id"
    ).fetchall()
    return [
        ArchiveEntry(doc_id, name, code, round_label, sha, read_original(sha, storage)[0])
        for doc_id, name, code, round_label, sha in rows
    ]


@dataclass(frozen=True)
class ArchiveOutcome:
    file: Path
    status: Literal["arquivado", "ja_existia", "desconhecido"]
    document_id: int | None = None


def archive_originals(
    conn: psycopg.Connection[Any], files: Iterable[Path], *, storage: Path, actor: str
) -> list[ArchiveOutcome]:
    """Completa o arquivo com PDFs de relatórios JÁ importados, reconhecidos pelo SHA-256.

    Não altera resultados. Ficheiros que não correspondem a nenhum documento são ignorados.
    """
    out: list[ArchiveOutcome] = []
    for file in files:
        data = file.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        row = conn.execute("SELECT id FROM document WHERE sha256 = %s", (sha,)).fetchone()
        if row is None:
            out.append(ArchiveOutcome(file, "desconhecido"))
            continue
        doc_id = int(row[0])
        if read_original(sha, storage)[0] == "disponivel":
            out.append(ArchiveOutcome(file, "ja_existia", doc_id))
            continue
        store_original(data, storage)
        conn.execute(
            "INSERT INTO audit_log (actor, action, entity, entity_id, details) VALUES "
            "(%s, 'arquivar_original', 'document', %s, jsonb_build_object('sha256', %s::text))",
            (actor, str(doc_id), sha),
        )
        out.append(ArchiveOutcome(file, "arquivado", doc_id))
    return out
