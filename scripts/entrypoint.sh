#!/bin/sh
# Starts the local llama.cpp server (Qwen2.5 Instruct), then the Tiny Town game server.
# Defaults keep the original Pi/CPU behaviour (1.5B model, CPU only, llama on 127.0.0.1).
# The Jetson CUDA image (Dockerfile.jetson) sets MODEL_PATH=...3b..., LLAMA_NGL=99, LLAMA_HOST=0.0.0.0.
set -eu
export LLAMA_URL="${LLAMA_URL:-http://127.0.0.1:8092}"
LLAMA_PORT="${LLAMA_URL##*:}"
MODEL_PATH="${MODEL_PATH:-/app/models/llm/qwen2.5-1.5b-instruct-q4_k_m.gguf}"
LLAMA_PID=""
APP_PID=""

cleanup() {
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
  echo "Starting llama-server model=${MODEL_PATH} ngl=${LLAMA_NGL:-0} host=${LLAMA_HOST:-127.0.0.1} port=${LLAMA_PORT}"
  # shellcheck disable=SC2086
  llama-server -m "$MODEL_PATH" --host "${LLAMA_HOST:-127.0.0.1}" --port "$LLAMA_PORT" \
    -c "${LLM_CTX:-4096}" -t "${LLAMA_THREADS:-4}" $NGL_ARGS --no-ui &
  LLAMA_PID=$!
fi

if command -v python >/dev/null 2>&1; then PY=python; else PY=python3; fi
$PY /app/app/server.py &
APP_PID=$!
wait "$APP_PID"
