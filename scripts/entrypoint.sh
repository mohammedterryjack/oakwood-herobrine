#!/bin/sh
# Starts the local llama.cpp server (Qwen2.5 Instruct), then the Tiny Town game server.
# Defaults keep the original Pi/CPU behaviour (1.5B model, CPU only, llama on 127.0.0.1).
# The Jetson CUDA image (Dockerfile.jetson) sets MODEL_PATH=...3b..., LLAMA_NGL=99, LLAMA_HOST=0.0.0.0,
# plus v22/v24 LLM_CTX=2048, LLAMA_FLASH_ATTN=1, LLAMA_KV_Q8=1 and DRAFT_MODEL_PATH=...0.5b...
# An explicit MODEL_PATH (the original Pi/CPU setting) takes precedence over LLM_MODEL_PATH.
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
}

if [ "${START_LLAMA:-1}" = "1" ]; then
  NGL_ARGS=""
  if [ -n "${LLAMA_NGL:-}" ]; then
    NGL_ARGS="-ngl ${LLAMA_NGL}"
  fi
  BASE_ARGS=""
  if [ "${LLAMA_FLASH_ATTN:-0}" = "1" ]; then
    BASE_ARGS="$BASE_ARGS -fa on"
    if [ "${LLAMA_KV_Q8:-1}" = "1" ]; then
      BASE_ARGS="$BASE_ARGS -ctk q8_0 -ctv q8_0"
    fi
  fi
  SPEC_TYPE="${LLAMA_SPEC_TYPE:-draft-simple}"
  SPEC_ARGS=""
  if [ -n "${DRAFT_MODEL_PATH:-}" ] && [ -f "$DRAFT_MODEL_PATH" ] && [ "$SPEC_TYPE" != "none" ]; then
    SPEC_ARGS="-md $DRAFT_MODEL_PATH -ngld ${LLAMA_NGLD:-99} --spec-type $SPEC_TYPE --spec-draft-n-max ${LLAMA_DRAFT_MAX:-3} --spec-draft-p-min ${LLAMA_DRAFT_PMIN:-0.6}"
  fi
  start_llama "$BASE_ARGS $SPEC_ARGS"

  if [ -n "$SPEC_ARGS" ]; then
    WAIT="${LLAMA_SPEC_HEALTH_WAIT:-120}"
    ok=0
    i=0
    while [ "$i" -lt "$WAIT" ]; do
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
    if [ "$ok" -eq 1 ] || [ "$ok" -eq 2 ]; then
      echo "llama_spec enabled type=${SPEC_TYPE} n_max=${LLAMA_DRAFT_MAX:-3} p_min=${LLAMA_DRAFT_PMIN:-0.6}"
    elif [ "$STOPPING" -eq 1 ]; then
      echo "llama_spec startup interrupted; not restarting"
    else
      echo "llama_spec failed health; restarting without speculation"
      kill "$LLAMA_PID" 2>/dev/null || true
      wait "$LLAMA_PID" 2>/dev/null || true
      start_llama "$BASE_ARGS"
    fi
  fi
fi

if command -v python >/dev/null 2>&1; then PY=python; else PY=python3; fi
$PY /app/app/server.py &
APP_PID=$!
wait "$APP_PID"
