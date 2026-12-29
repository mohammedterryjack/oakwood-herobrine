#!/bin/sh
# Starts the local llama.cpp server (Qwen2.5 Instruct), then the Tiny Town game server.
# The game server is started immediately so 8091 can answer /health while llama is still loading.
# Speculation checks run in the background and must not delay the app.
#
# Speculation (llama.cpp b13584): -md alone loads the draft model but does not select draft-simple
# for a plain Qwen draft. --spec-type draft-simple is required. Override with:
#   LLAMA_SPEC_TYPE   (default draft-simple; set none to disable)
#   LLAMA_DRAFT_MAX   (default 3)
#   LLAMA_DRAFT_PMIN  (default 0.6)
# If the speculative server exits before becoming healthy, restart once without speculation.
set -eu
export LLAMA_URL="${LLAMA_URL:-http://127.0.0.1:8092}"
LLAMA_PORT="${LLAMA_URL##*:}"
MODEL_PATH="${MODEL_PATH:-${LLM_MODEL_PATH:-/app/models/llm/qwen2.5-1.5b-instruct-q4_k_m.gguf}}"
# LLAMA_MODEL_QUANT is reserved for a Q4_0 file. The image ships Q4_K_M only.
if [ "${LLAMA_MODEL_QUANT:-}" = "q4_0" ] && [ -f /app/models/llm/qwen2.5-3b-instruct-q4_0.gguf ]; then
  MODEL_PATH=/app/models/llm/qwen2.5-3b-instruct-q4_0.gguf
elif [ "${LLAMA_MODEL_QUANT:-}" = "q4_0" ]; then
  echo "ERROR LLAMA_MODEL_QUANT=q4_0 requested but q4_0 file is not in the image; using ${MODEL_PATH}"
fi
LLAMA_PID=""
APP_PID=""
SPEC_WATCH_PID=""
PIDFILE="/tmp/oakwood-llama.pid"
STOPPING=0

cleanup() {
  STOPPING=1
  if [ -n "$SPEC_WATCH_PID" ]; then
    kill "$SPEC_WATCH_PID" 2>/dev/null || true
  fi
  if [ -n "$APP_PID" ]; then
    kill "$APP_PID" 2>/dev/null || true
  fi
  if [ -f "$PIDFILE" ]; then
    kill "$(cat "$PIDFILE")" 2>/dev/null || true
  elif [ -n "$LLAMA_PID" ]; then
    kill "$LLAMA_PID" 2>/dev/null || true
  fi
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

llama_healthy() {
  if command -v python3 >/dev/null 2>&1; then PYH=python3; else PYH=python; fi
  "$PYH" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:${LLAMA_PORT}/health', timeout=2)" >/dev/null 2>&1
}

start_llama() {
  # $1 = extra args
  echo "Starting llama-server model=${MODEL_PATH} ngl=${LLAMA_NGL:-0} ctx=${LLM_CTX:-4096} extra=${1:-none} host=${LLAMA_HOST:-127.0.0.1} port=${LLAMA_PORT}"
  # shellcheck disable=SC2086
  llama-server -m "$MODEL_PATH" --host "${LLAMA_HOST:-127.0.0.1}" --port "$LLAMA_PORT" \
    -c "${LLM_CTX:-4096}" -t "${LLAMA_THREADS:-4}" $NGL_ARGS $1 --no-ui &
  LLAMA_PID=$!
  echo "$LLAMA_PID" > "$PIDFILE"
}

watch_spec() {
  WAIT="${LLAMA_SPEC_HEALTH_WAIT:-120}"
  ok=0
  i=0
  while [ "$i" -lt "$WAIT" ]; do
    if [ "$STOPPING" -eq 1 ]; then
      return 0
    fi
    if llama_healthy; then
      ok=1
      break
    fi
    if ! kill -0 "$LLAMA_PID" 2>/dev/null; then
      set +e
      wait "$LLAMA_PID"
      died=$?
      set -e
      if [ "$died" -eq 0 ]; then
        ok=2
      fi
      break
    fi
    i=$((i + 1))
    sleep 1
  done
  if [ "$STOPPING" -eq 1 ]; then
    echo "llama_spec startup interrupted; not restarting"
    return 0
  fi
  if [ "$ok" -eq 1 ]; then
    echo "llama_spec enabled type=${SPEC_TYPE} n_max=${LLAMA_DRAFT_MAX:-3} p_min=${LLAMA_DRAFT_PMIN:-0.6}"
  elif [ "$ok" -eq 2 ]; then
    echo "llama_spec draft process exited cleanly before health; leaving it stopped"
  else
    echo "ERROR llama_spec failed health; restarting without speculation"
    kill "$LLAMA_PID" 2>/dev/null || true
    wait "$LLAMA_PID" 2>/dev/null || true
    start_llama "$BASE_ARGS"
  fi
}

NGL_ARGS=""
BASE_ARGS=""
SPEC_ARGS=""
SPEC_TYPE="${LLAMA_SPEC_TYPE:-draft-simple}"

if [ "${START_LLAMA:-1}" = "1" ]; then
  if [ -n "${LLAMA_NGL:-}" ]; then
    NGL_ARGS="-ngl ${LLAMA_NGL}"
  fi
  if [ "${LLAMA_FLASH_ATTN:-0}" = "1" ]; then
    BASE_ARGS="$BASE_ARGS -fa on"
  fi
  # KV cache: default stays q8_0 when flash attention is on. LLAMA_KV_TYPE=f16 or q8_0 overrides.
  KV_TYPE="${LLAMA_KV_TYPE:-}"
  if [ -z "$KV_TYPE" ] && [ "${LLAMA_FLASH_ATTN:-0}" = "1" ] && [ "${LLAMA_KV_Q8:-1}" = "1" ]; then
    KV_TYPE="q8_0"
  fi
  if [ -n "$KV_TYPE" ]; then
    if [ "$KV_TYPE" = "q8_0" ] && [ "${LLAMA_FLASH_ATTN:-0}" != "1" ]; then
      echo "ERROR LLAMA_KV_TYPE=q8_0 needs flash attention; leaving KV cache at f16"
    else
      BASE_ARGS="$BASE_ARGS -ctk $KV_TYPE -ctv $KV_TYPE"
    fi
  fi
  if [ -n "${LLAMA_UBATCH:-}" ]; then
    BASE_ARGS="$BASE_ARGS -ub ${LLAMA_UBATCH}"
  fi
  if [ -n "${LLAMA_PARALLEL:-}" ]; then
    BASE_ARGS="$BASE_ARGS -np ${LLAMA_PARALLEL}"
  fi
  if [ "$SPEC_TYPE" = "none" ]; then
    SPEC_ARGS=""
  elif [ "$SPEC_TYPE" = "ngram-simple" ]; then
    SPEC_ARGS="--spec-type ngram-simple"
  elif [ -n "${DRAFT_MODEL_PATH:-}" ] && [ -f "$DRAFT_MODEL_PATH" ]; then
    SPEC_ARGS="-md $DRAFT_MODEL_PATH -ngld ${LLAMA_NGLD:-99} --spec-type $SPEC_TYPE --spec-draft-n-max ${LLAMA_DRAFT_MAX:-3} --spec-draft-p-min ${LLAMA_DRAFT_PMIN:-0.6}"
  fi
  echo "llama_knobs spec=${SPEC_TYPE} draft_max=${LLAMA_DRAFT_MAX:-3} p_min=${LLAMA_DRAFT_PMIN:-0.6} kv=${KV_TYPE:-f16} ub=${LLAMA_UBATCH:-default} threads=${LLAMA_THREADS:-4} np=${LLAMA_PARALLEL:-default} model=${MODEL_PATH}"
  start_llama "$BASE_ARGS $SPEC_ARGS"
  if [ -n "$SPEC_ARGS" ]; then
    watch_spec &
    SPEC_WATCH_PID=$!
  fi
fi

if command -v python >/dev/null 2>&1; then PY=python; else PY=python3; fi
echo "Starting Oakwood app with ${PY} ${APP_SERVER:-/app/app/server.py}"
set +e
$PY "${APP_SERVER:-/app/app/server.py}" &
APP_PID=$!
wait "$APP_PID"
app_status=$?
set -e
if [ "$STOPPING" -eq 0 ] && [ "$app_status" -ne 0 ]; then
  echo "ERROR Oakwood app exited with status ${app_status}"
fi
exit "$app_status"
