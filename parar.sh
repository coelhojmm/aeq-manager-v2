#!/bin/sh
# Pára a aplicação. Os dados ficam guardados no volume do Docker e voltam com ./arrancar.sh.
# ATENÇÃO: não use «docker compose down -v» — o «-v» apaga a base de dados.
set -eu
cd "$(dirname "$0")"
docker compose stop
echo "Aplicação parada. Os dados estão guardados."
