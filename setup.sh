#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

log() {
  printf "\n==> %s\n" "$1"
}

warn() {
  printf "\nWarning: %s\n" "$1" >&2
}

require_command() {
  if ! command -v "$1" >/dev/null 2>&1; then
    printf "Missing required command: %s\n" "$1" >&2
    exit 1
  fi
}

copy_env_if_missing() {
  local example_file="$1"
  local target_file="$2"

  if [[ ! -f "$example_file" ]]; then
    return
  fi

  if [[ -f "$target_file" ]]; then
    log "Keeping existing ${target_file}"
    return
  fi

  cp "$example_file" "$target_file"
  log "Created ${target_file} from ${example_file}"
}

start_redis_if_available() {
  if [[ "${SKIP_REDIS:-}" == "1" ]]; then
    log "Skipping Redis because SKIP_REDIS=1"
    return
  fi

  if ! command -v docker >/dev/null 2>&1; then
    warn "Docker is not installed. Redis was not started. The backend can still use memory fallback unless REQUIRE_REDIS=true."
    return
  fi

  if ! docker compose version >/dev/null 2>&1; then
    warn "Docker Compose is not available. Redis was not started."
    return
  fi

  log "Starting Redis"
  (cd "$ROOT_DIR" && docker compose up -d redis)
}

install_backend() {
  log "Installing backend dependencies"
  cd "$ROOT_DIR/backend"

  if command -v uv >/dev/null 2>&1; then
    uv sync
    return
  fi

  require_command python3
  python3 -m venv .venv
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -e .
}

install_frontend() {
  log "Installing frontend dependencies"
  require_command npm
  (cd "$ROOT_DIR/frontend" && npm install)
}

print_next_steps() {
  cat <<'EOF'

Setup complete.

Start the backend:
  make backend

Start the frontend in another terminal:
  make frontend

Optional:
  SKIP_REDIS=1 ./setup.sh   # install dependencies without starting Redis

EOF
}

main() {
  log "Preparing local demo setup"
  cd "$ROOT_DIR"

  copy_env_if_missing "backend/.env.example" "backend/.env"
  copy_env_if_missing "frontend/.env.example" "frontend/.env"

  install_backend
  install_frontend
  start_redis_if_available
  print_next_steps
}

main "$@"
