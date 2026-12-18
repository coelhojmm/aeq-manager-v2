#!/bin/sh
# Antes de arrancar a API, aplica as migrações pendentes da base de dados (idempotente:
# numa base já actualizada não faz nada). Outros comandos (ex.: aeq.cli) passam directo.
set -e
if [ "$1" = "uvicorn" ]; then
  echo "A aplicar migrações da base de dados..."
  alembic upgrade head
fi
exec "$@"
