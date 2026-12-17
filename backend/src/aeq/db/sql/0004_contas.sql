-- AEQ Manager 2.0 — migração 0004: contas locais e sessões (decisão de 15/12/2026)
--
-- * Palavras-passe guardadas apenas como hash Argon2id (nunca em claro).
-- * Sessões identificadas por um token aleatório; a base guarda só o SHA-256 do token,
--   pelo que uma cópia da base não permite sequestrar sessões.
-- * Utilizadores não se apagam (a autoria dos registos tem de continuar resolúvel):
--   desactivam-se.
SET search_path TO aeq;

CREATE TABLE app_user (
    id              serial PRIMARY KEY,
    username        text NOT NULL UNIQUE CHECK (username ~ '^[a-z0-9._-]{2,40}$'),
    display_name    text NOT NULL CHECK (length(trim(display_name)) >= 2),
    password_hash   text NOT NULL CHECK (password_hash LIKE '$argon2id$%'),
    role            text NOT NULL CHECK (role IN ('leitura', 'tecnico', 'admin')),
    active          boolean NOT NULL DEFAULT true,
    failed_attempts integer NOT NULL DEFAULT 0,
    locked_until    timestamptz,
    created_at      timestamptz NOT NULL DEFAULT now(),
    created_by      text NOT NULL,
    password_changed_at timestamptz NOT NULL DEFAULT now()
);
CREATE TRIGGER app_user_no_delete BEFORE DELETE ON app_user
    FOR EACH ROW EXECUTE FUNCTION aeq.forbid_change();

CREATE TABLE app_session (
    token_sha256 char(64) PRIMARY KEY CHECK (token_sha256 ~ '^[0-9a-f]{64}$'),
    user_id      integer NOT NULL REFERENCES app_user,
    created_at   timestamptz NOT NULL DEFAULT now(),
    last_seen_at timestamptz NOT NULL DEFAULT now(),
    expires_at   timestamptz NOT NULL,
    revoked_at   timestamptz
);
CREATE INDEX app_session_user ON app_session (user_id) WHERE revoked_at IS NULL;
