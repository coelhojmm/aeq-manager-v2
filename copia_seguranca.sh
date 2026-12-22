#!/bin/sh
# Cópia de segurança completa: base de dados + PDFs originais.
# Uso:  ./copia_seguranca.sh [pasta de destino]     (por omissão: dados/)
#   <destino>/copia_AAAA-MM-DD_HHMMSS.dump   uma por execução
#   <destino>/copia_originais/               acumulada: só se acrescentam os PDFs em falta
# Nunca apaga nem substitui cópias anteriores. Sai com erro se algum PDF não conferir.
set -eu
DEST="${1:-}"
[ -z "$DEST" ] || { mkdir -p "$DEST"; DEST="$(cd "$DEST" && pwd)"; }
cd "$(dirname "$0")"
[ -n "$DEST" ] || DEST="$(pwd)/dados"

sha() { if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d' ' -f1; }

DUMP="$DEST/copia_$(date +%Y-%m-%d_%H%M%S).dump"
docker compose exec -T db pg_dump -U aeq -d aeq -Fc </dev/null > "$DUMP.tmp" \
  || { rm -f "$DUMP.tmp"; echo "ERRO: a cópia da base de dados falhou." >&2; exit 1; }
mv "$DUMP.tmp" "$DUMP"
echo "Base de dados: $DUMP"

# O nome de cada PDF é o seu SHA-256, por isso a cópia pode ser verificada sem a aplicação.
ARQ="$DEST/copia_originais"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
docker compose cp api:/app/data/documentos/. "$TMP" >/dev/null 2>&1 \
  || { echo "ERRO: não foi possível copiar os PDFs originais." >&2; exit 1; }
novos=0; maus=0
for f in "$TMP"/??/*.pdf; do
  [ -e "$f" ] || continue
  nome="$(basename "$f" .pdf)"; sub="$(basename "$(dirname "$f")")"
  if [ "$(sha "$f")" != "$nome" ]; then
    echo "ERRO: PDF alterado no arquivo, não copiado: $nome" >&2; maus=$((maus + 1)); continue
  fi
  alvo="$ARQ/$sub/$nome.pdf"
  if [ ! -e "$alvo" ]; then
    mkdir -p "$ARQ/$sub"; cp "$f" "$alvo.tmp"; mv "$alvo.tmp" "$alvo"; novos=$((novos + 1))
  fi
  [ "$(sha "$alvo")" = "$nome" ] || { echo "ERRO: cópia danificada: $alvo" >&2; maus=$((maus + 1)); }
done
echo "PDFs originais: $novos novo(s) em $ARQ"

# Confirma na base que não falta nenhum original.
docker compose exec -T api python -m aeq.cli verificar-originais </dev/null || maus=$((maus + 1))
[ "$maus" = 0 ] || { echo "ATENÇÃO: cópia incompleta, ver mensagens acima." >&2; exit 1; }
