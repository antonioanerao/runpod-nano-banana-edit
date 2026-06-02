#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
ENV_FILE="${PROJECT_ROOT}/.env"

token="${1:-}"
if [[ -z "${token}" ]]; then
  echo "Uso: $(basename "$0") <token>" >&2
  exit 1
fi

MYSQL_CONTAINER="${MYSQL_CONTAINER:-figurinhas_mysql}"
DB_HOST="${DB_HOST:-}"
DB_PORT="${DB_PORT:-}"
DB_NAME="${DB_NAME:-}"
DB_USER="${DB_USER:-}"
DB_PASSWORD="${DB_PASSWORD:-}"

if [[ -f "${ENV_FILE}" ]]; then
  DB_HOST="${DB_HOST:-$(awk -F= '$1=="DB_HOST"{print $2}' "${ENV_FILE}" | head -n1 | sed -e 's/^"//' -e 's/"$//')}"
  DB_PORT="${DB_PORT:-$(awk -F= '$1=="DB_PORT"{print $2}' "${ENV_FILE}" | head -n1 | sed -e 's/^"//' -e 's/"$//')}"
  DB_NAME="${DB_NAME:-$(awk -F= '$1=="DB_NAME"{print $2}' "${ENV_FILE}" | head -n1 | sed -e 's/^"//' -e 's/"$//')}"
  DB_USER="${DB_USER:-$(awk -F= '$1=="DB_USER"{print $2}' "${ENV_FILE}" | head -n1 | sed -e 's/^"//' -e 's/"$//')}"
  DB_PASSWORD="${DB_PASSWORD:-$(awk -F= '$1=="DB_PASSWORD"{print $2}' "${ENV_FILE}" | head -n1 | sed -e 's/^"//' -e 's/"$//')}"
fi

DB_HOST="${DB_HOST:-figurinhas_mysql}"
DB_PORT="${DB_PORT:-3306}"

if [[ -z "${DB_NAME}" || -z "${DB_USER}" || -z "${DB_PASSWORD}" ]]; then
  echo "DB_NAME/DB_USER/DB_PASSWORD não configurados. Verifique ${ENV_FILE}." >&2
  exit 1
fi

token_sql="$(TOKEN="${token}" python - <<'PY'
import os
token = os.environ["TOKEN"]
print(token.replace("'", "''"))
PY
)"

docker exec "${MYSQL_CONTAINER}" mysql \
  -u"${DB_USER}" -p"${DB_PASSWORD}" \
  -h"${DB_HOST}" -P"${DB_PORT}" \
  "${DB_NAME}" \
  -e "INSERT INTO allowed_tokens (token, active) VALUES ('${token_sql}', 1) ON DUPLICATE KEY UPDATE active=1;"

echo "Token cadastrado/reativado: ${token}"
