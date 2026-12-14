#!/bin/sh
set -eu

# Vercel's container router sends HTTP traffic to port 80 by default. The
# PORT variable can override it in project settings.
export PORT="${PORT:-80}"
export API_BASE_URL="${API_BASE_URL:-http://127.0.0.1:8000}"

# Hosted deployments must use durable PostgreSQL storage. The application
# retains SQLite automatically when DATABASE_URL is absent for local work.
if [ -z "${DATABASE_URL:-}" ]; then
  echo "ERROR: DATABASE_URL is required for hosted deployment; refusing ephemeral SQLite storage." >&2
  exit 1
fi

if [ -z "${GEMINI_API_KEY:-}" ]; then
  echo "WARNING: GEMINI_API_KEY is not configured; judge and query-embedding calls will fail." >&2
fi

exec /usr/bin/supervisord -n -c /etc/supervisor/supervisord.conf
