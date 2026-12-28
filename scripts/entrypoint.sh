#!/bin/sh
# Starts the local llama.cpp server (Qwen2.5 Instruct), then the Tiny Town game server.
# Defaults keep the original Pi/CPU behaviour (1.5B model, CPU only, llama on 127.0.0.1).
# The Jetson CUDA image (Dockerfile.jetson) sets LLM_MODEL_PATH=...1.5b..., LLAMA_NGL=99, LLAMA_HOST=0.0.0.0,
# plus LLM_CTX=2048, LLAMA_FLASH_ATTN=1 and LLAMA_KV_Q8=1. DRAFT_MODEL_PATH optionally enables speculative decoding.
# An explicit MODEL_PATH (the original Pi/CPU setting) takes precedence over LLM_MODEL_PATH.
set -eu
export LLAMA_URL="${LLAMA_URL:-http://127.0.0.1:8092}"
LLAMA_PORT="${LLAMA_URL##*:}"
MODEL_PATH="${MODEL_PATH:-${LLM_MODEL_PATH:-/app/models/llm/qwen2.5-1.5b-instruct-q4_k_m.gguf}}"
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
  # v22 speedups (llama.cpp b13584 syntax, verified against common/arg.cpp):
  #   -fa on                 Flash Attention takes a value: on|off|auto (a bare -fa would swallow the next arg)
  #   -ctk q8_0 -ctv q8_0    quantized KV cache; a quantized V cache needs Flash Attention, so tie it to -fa on
  #   -md / -ngld / --spec-draft-n-max   draft-model speculative decoding
  #                          (--draft-max was removed in b13584 and aborts startup, so it is not used)
  EXTRA_ARGS=""
  if [ "${LLAMA_FLASH_ATTN:-0}" = "1" ]; then
    EXTRA_ARGS="$EXTRA_ARGS -fa on"
    if [ "${LLAMA_KV_Q8:-1}" = "1" ]; then
      EXTRA_ARGS="$EXTRA_ARGS -ctk q8_0 -ctv q8_0"
    fi
  fi
  DRAFT_INFO="none"
  if [ -n "${DRAFT_MODEL_PATH:-}" ] && [ -f "$DRAFT_MODEL_PATH" ]; then
    EXTRA_ARGS="$EXTRA_ARGS -md $DRAFT_MODEL_PATH -ngld ${LLAMA_NGLD:-99} --spec-draft-n-max ${LLAMA_DRAFT_MAX:-6}"
    DRAFT_INFO="$DRAFT_MODEL_PATH"
  fi
  echo "Starting llama-server model=${MODEL_PATH} ngl=${LLAMA_NGL:-0} ctx=${LLM_CTX:-4096} draft=${DRAFT_INFO} extra=${EXTRA_ARGS:-none} host=${LLAMA_HOST:-127.0.0.1} port=${LLAMA_PORT}"
  # shellcheck disable=SC2086
  llama-server -m "$MODEL_PATH" --host "${LLAMA_HOST:-127.0.0.1}" --port "$LLAMA_PORT" \
    -c "${LLM_CTX:-4096}" -t "${LLAMA_THREADS:-4}" $NGL_ARGS $EXTRA_ARGS --no-ui &
  LLAMA_PID=$!
fi

if command -v python >/dev/null 2>&1; then PY=python; else PY=python3; fi
$PY /app/app/server.py &
APP_PID=$!
wait "$APP_PID"
