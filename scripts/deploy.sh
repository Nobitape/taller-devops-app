#!/usr/bin/env bash
# Uso: scripts/deploy.sh <dev|prod> [auth|web]
#   dev  -> proyecto compose "app_dev",  puertos web 15000 / auth 18000
#   prod -> proyecto compose "app_prod", puertos web 25000 / auth 28000
# Sin segundo argumento despliega todos los servicios.
set -euo pipefail

ENVIRONMENT="${1:?uso: deploy.sh <dev|prod> [auth|web]}"
SERVICE="${2:-}"

case "$ENVIRONMENT" in
  dev)  export AUTH_PORT=18000 WEB_PORT=15000 APP_ENV=development ;;
  prod) export AUTH_PORT=28000 WEB_PORT=25000 APP_ENV=production ;;
  *) echo "Entorno invalido: $ENVIRONMENT" >&2; exit 2 ;;
esac

PROJECT="app_${ENVIRONMENT}"

echo ">> [Compilar] construyendo imagenes (${PROJECT}) ${SERVICE}"
docker compose -p "$PROJECT" build ${SERVICE:+"$SERVICE"}

echo ">> [Desplegar] levantando contenedores"
if [[ -n "$SERVICE" ]]; then
  # Despliegue de un solo servicio: Redis siempre disponible, sin tocar al otro servicio
  docker compose -p "$PROJECT" up -d redis
  docker compose -p "$PROJECT" up -d --no-deps "$SERVICE"
else
  docker compose -p "$PROJECT" up -d
fi

docker compose -p "$PROJECT" ps
echo ">> Web:  http://localhost:${WEB_PORT}"
echo ">> Auth: http://localhost:${AUTH_PORT}/docs"
