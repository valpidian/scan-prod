#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_DIR="${ROOT_DIR}/.venv"
LOG_FILE="${ROOT_DIR}/logs/server.log"
PID_FILE="${ROOT_DIR}/logs/server.pid"
APP_PORT="${PORT:-5055}"

show_help() {
  cat <<'EOF'
manager_server.sh - Management server local (WSL)

Utilizare:
  ./ops/manager_server.sh <comanda>

Comenzi:
  start     Porneste serverul in background
  stop      Opreste serverul
  restart   Restart server (stop + start)
  status    Afiseaza starea serverului
  logs      Urmareste logurile live (tail -f)
  help      Afiseaza acest mesaj

Exemple:
  ./ops/manager_server.sh start
  ./ops/manager_server.sh status
  ./ops/manager_server.sh logs
EOF
}

show_quick_commands() {
  echo
  echo "Comenzi esentiale:"
  echo "  ./ops/manager_server.sh status"
  echo "  ./ops/manager_server.sh logs"
  echo "  ./ops/manager_server.sh restart"
  echo "  ./ops/manager_server.sh stop"
}

ensure_dirs() {
  mkdir -p "${ROOT_DIR}/logs"
}

is_running() {
  if [[ -f "${PID_FILE}" ]]; then
    local pid
    pid="$(cat "${PID_FILE}")"
    if [[ -n "${pid}" ]] && kill -0 "${pid}" 2>/dev/null; then
      return 0
    fi
  fi
  return 1
}

start_server() {
  ensure_dirs
  if is_running; then
    echo "Server deja pornit (PID: $(cat "${PID_FILE}"))."
    show_quick_commands
    return 0
  fi
  if [[ ! -d "${VENV_DIR}" ]]; then
    echo "Lipseste virtualenv: ${VENV_DIR}"
    echo "Ruleaza: python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt"
    return 1
  fi
  cd "${ROOT_DIR}"
  # shellcheck disable=SC1091
  source "${VENV_DIR}/bin/activate"
  nohup python run.py >> "${LOG_FILE}" 2>&1 &
  local pid=$!
  echo "${pid}" > "${PID_FILE}"
  sleep 1
  if kill -0 "${pid}" 2>/dev/null; then
    echo "Server pornit (PID: ${pid}) pe http://127.0.0.1:${APP_PORT}"
    show_quick_commands
  else
    echo "Pornirea serverului a eșuat. Verifică logurile: ${LOG_FILE}"
    return 1
  fi
}

stop_server() {
  if ! is_running; then
    rm -f "${PID_FILE}"
    echo "Serverul nu rulează."
    return 0
  fi
  local pid
  pid="$(cat "${PID_FILE}")"
  kill "${pid}" 2>/dev/null || true
  sleep 1
  if kill -0 "${pid}" 2>/dev/null; then
    kill -9 "${pid}" 2>/dev/null || true
  fi
  rm -f "${PID_FILE}"
  echo "Server oprit."
}

status_server() {
  if is_running; then
    echo "RUNNING (PID: $(cat "${PID_FILE}"))"
  else
    echo "STOPPED"
  fi
}

logs_server() {
  ensure_dirs
  tail -n 80 -f "${LOG_FILE}"
}

case "${1:-help}" in
  start)
    start_server
    ;;
  stop)
    stop_server
    ;;
  restart)
    stop_server
    start_server
    ;;
  status)
    status_server
    ;;
  logs)
    logs_server
    ;;
  help|-h|--help)
    show_help
    ;;
  *)
    echo "Comanda necunoscuta: ${1:-}"
    echo
    show_help
    exit 1
    ;;
esac
