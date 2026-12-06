#! /usr/bin/env bash
# Prepare a git worktree to run beside this checkout, on its own database.
# Usage, from any checkout: scripts/worktree-setup.sh <worktree-path> <database-name>
# The worktree's .env points DATABASE_URL at <database-name>, so its server,
# migrations and tests never touch this checkout's database.

set -euo pipefail

if [ $# -ne 2 ]; then
  echo "Usage: $0 <worktree-path> <database-name>" >&2
  exit 2
fi
worktree=$(realpath "$1")
database=$2
if ! [[ $database =~ ^[a-z_][a-z0-9_]*$ ]]; then
  echo "Use a lowercase database name: letters, digits and underscores." >&2
  exit 2
fi
here=$(git rev-parse --show-toplevel)
# The main checkout runs the shared database. Compose names its project after
# the folder, so name it explicitly to reach that database from any checkout.
main=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")
compose=(docker compose -p "$(basename "$main")" --project-directory "$main")
if [ ! -f "$worktree/.git" ]; then
  echo "$worktree is not a git worktree: create it with 'git worktree add' first." >&2
  exit 2
fi

# Settings: this checkout's .env, with the database swapped.
sed -E "s#^(DATABASE_URL=.*/)[^/?]+#\1$database#" "$here/.env" > "$worktree/.env"
grep -q "^DATABASE_URL=.*/$database" "$worktree/.env" || {
  echo "Could not point DATABASE_URL at $database in $worktree/.env" >&2
  exit 1
}

"${compose[@]}" up -d --wait db
"${compose[@]}" exec -T db psql -U postgres -d postgres -tAc \
  "SELECT 1 FROM pg_database WHERE datname = '$database'" | grep -q 1 ||
  "${compose[@]}" exec -T db psql -U postgres -d postgres -c \
    "CREATE DATABASE $database"

# The backend serves the built frontend, and its tests start the app.
(cd "$worktree" && bun install)
(cd "$worktree/frontend" && bun run build)
(cd "$worktree/backend" && uv sync && uv run bash scripts/prestart.sh)

echo "Ready: $worktree on database $database."
