#!/bin/sh
# Starts the local llama.cpp server (Qwen2.5 Instruct), then the Tiny Town game server.
# The game server is started immediately so 8091 can answer /health while llama is still loading.
#
# Optional llama-server knobs, all env-overridable:
#   LLAMA_KV_TYPE     q8_0 (default when flash attention is on) or f16
#   LLAMA_UBATCH      -ub, omitted unless set
#   LLAMA_THREADS     -t, default 4
#   LLAMA_PARALLEL    -np, omitted unless set
#   LLAMA_MODEL_QUANT q4_0 only if that file is present; otherwise the shipped Q4_K_M stays
set -eu
export LLAMA_URL="${LLAMA_URL:-http://127.0.0.1:8092}"
LLAMA_PORT="${LLAMA_URL##*:}"
MODEL_PATH="${MODEL_PATH:-${LLM_MODEL_PATH:-/app/models/llm/qwen2.5-1.5b-instruct-q4_k_m.gguf}}"
if [ "${LLAMA_MODEL_QUANT:-}" = "q4_0" ] && [ -f /app/models/llm/qwen2.5-3b-instruct-q4_0.gguf ]; then
  MODEL_PATH=/app/models/llm/qwen2.5-3b-instruct-q4_0.gguf
elif [ "${LLAMA_MODEL_QUANT:-}" = "q4_0" ]; then
  echo "ERROR LLAMA_MODEL_QUANT=q4_0 requested but q4_0 file is not in the image; using ${MODEL_PATH}"
fi
LLAMA_PID=""
APP_PID=""
STOPPING=0

cleanup() {
  STOPPING=1
  if [ -n "$APP_PID" ]; then
    kill "$APP_PID" 2>/dev/null || true
  fi
  if [ -n "$LLAMA_PID" ]; then
    kill "$LLAMA_PID" 2>/dev/null || true
  fi
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

if [ "${START_LLAMA:-1}" = "1" ]; then
  NGL_ARGS=""
  if [ -n "${LLAMA_NGL:-}" ]; then
    NGL_ARGS="-ngl ${LLAMA_NGL}"
  fi
  EXTRA_ARGS=""
  if [ "${LLAMA_FLASH_ATTN:-0}" = "1" ]; then
    EXTRA_ARGS="$EXTRA_ARGS -fa on"
  fi
  KV_TYPE="${LLAMA_KV_TYPE:-}"
  if [ -z "$KV_TYPE" ] && [ "${LLAMA_FLASH_ATTN:-0}" = "1" ] && [ "${LLAMA_KV_Q8:-1}" = "1" ]; then
    KV_TYPE="q8_0"
  fi
  if [ -n "$KV_TYPE" ]; then
    if [ "$KV_TYPE" = "q8_0" ] && [ "${LLAMA_FLASH_ATTN:-0}" != "1" ]; then
      echo "ERROR LLAMA_KV_TYPE=q8_0 needs flash attention; leaving KV cache at f16"
    else
      EXTRA_ARGS="$EXTRA_ARGS -ctk $KV_TYPE -ctv $KV_TYPE"
    fi
  fi
  if [ -n "${LLAMA_UBATCH:-}" ]; then
    EXTRA_ARGS="$EXTRA_ARGS -ub ${LLAMA_UBATCH}"
  fi
  if [ -n "${LLAMA_PARALLEL:-}" ]; then
    EXTRA_ARGS="$EXTRA_ARGS -np ${LLAMA_PARALLEL}"
  fi
  echo "llama_knobs kv=${KV_TYPE:-f16} ub=${LLAMA_UBATCH:-default} threads=${LLAMA_THREADS:-4} np=${LLAMA_PARALLEL:-default} model=${MODEL_PATH}"
  echo "Starting llama-server model=${MODEL_PATH} ngl=${LLAMA_NGL:-0} ctx=${LLM_CTX:-4096} extra=${EXTRA_ARGS:-none} host=${LLAMA_HOST:-127.0.0.1} port=${LLAMA_PORT}"
  # shellcheck disable=SC2086
  llama-server -m "$MODEL_PATH" --host "${LLAMA_HOST:-127.0.0.1}" --port "$LLAMA_PORT" \
    -c "${LLM_CTX:-4096}" -t "${LLAMA_THREADS:-4}" $NGL_ARGS $EXTRA_ARGS --no-ui &
  LLAMA_PID=$!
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
