#!/bin/sh
# AEQ Manager 2.0 — arranque local com Docker (Mac ou Linux).
# Uso: abrir o Terminal na pasta do projecto e correr  ./arrancar.sh
# Pode correr-se sempre que se quiser abrir a aplicação: os passos já feitos são saltados.
set -eu
cd "$(dirname "$0")"
PORTA="${AEQ_WEB_PORT:-5173}"
URL="http://localhost:$PORTA"

passo() { printf '\n==> %s\n' "$1"; }
erro() { printf '\nERRO: %s\n' "$1" >&2; exit 1; }

# 1. Docker disponível?
command -v docker >/dev/null 2>&1 || erro "Docker não encontrado. Instale o Docker Desktop e volte a tentar."
docker info >/dev/null 2>&1 || erro "O Docker não está a correr. Abra a aplicação Docker Desktop, espere que fique pronta e volte a tentar."

# 2. Ficheiro .env com a palavra-passe da base de dados (gerada uma vez, aleatória, só local).
if [ ! -f .env ]; then
  passo "A criar o ficheiro .env com uma palavra-passe aleatória para a base de dados"
  printf 'AEQ_DB_PASSWORD=%s\n' "$(openssl rand -hex 24)" > .env
  chmod 600 .env
fi

# 3. Base de dados.
passo "A arrancar a base de dados"
docker compose up -d db </dev/null
printf 'A aguardar que a base de dados fique pronta'
i=0
until docker compose exec -T db pg_isready -U aeq -d aeq </dev/null >/dev/null 2>&1; do
  i=$((i + 1)); [ "$i" -gt 60 ] && erro "A base de dados não respondeu em 2 minutos."
  printf '.'; sleep 2
done
echo " pronta."

# 4. Carga inicial (só se a base estiver vazia e existir dados/aeq_dados.dump).
VAZIA=$(docker compose exec -T db psql -U aeq -d aeq -Atc \
  "SELECT count(*) FROM information_schema.schemata WHERE schema_name = 'aeq'" </dev/null)
if [ "$VAZIA" = "0" ] && [ -f dados/aeq_dados.dump ]; then
  passo "A carregar a cópia inicial da base de dados (dados/aeq_dados.dump)"
  docker compose exec -T db pg_restore -U aeq -d aeq --no-owner --no-privileges --exit-on-error \
    < dados/aeq_dados.dump
fi

# 5. Servidor e interface (a 1.ª vez demora alguns minutos a construir as imagens).
passo "A construir e arrancar o servidor e a interface"
docker compose up -d --build api web </dev/null
printf 'A aguardar pela aplicação'
i=0
until curl -fs "$URL/api/saude" >/dev/null 2>&1; do
  i=$((i + 1)); [ "$i" -gt 90 ] && erro "A aplicação não respondeu. Veja os registos com: docker compose logs api"
  printf '.'; sleep 2
done
echo " pronta."

# 6. Primeiro administrador (só se ainda não houver nenhum activo).
ADMINS=$(docker compose exec -T db psql -U aeq -d aeq -Atc \
  "SELECT count(*) FROM aeq.app_user WHERE active AND role = 'admin'" </dev/null)
if [ "$ADMINS" = "0" ]; then
  passo "Criar a sua conta de administrador"
  echo "A palavra-passe tem de ter pelo menos 15 caracteres (pode ser uma frase)."
  printf 'Nome de utilizador (ex.: jose.coelho): '; read -r UTIL
  printf 'Nome a mostrar (ex.: José Coelho): '; read -r NOME
  TTY=""; [ -t 0 ] || TTY="-T"   # sem terminal interactivo (ex.: testes automáticos)
  docker compose exec $TTY api python -m aeq.cli criar-utilizador \
    --utilizador "$UTIL" --nome "$NOME" --perfil admin --actor "instalacao-local"
fi

passo "Aplicação disponível em $URL"
command -v open >/dev/null 2>&1 && open "$URL" || true
echo "Para parar: ./parar.sh   (os dados ficam guardados)"
