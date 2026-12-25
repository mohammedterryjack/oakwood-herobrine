#!/bin/sh
# Run Tiny Town locally without Docker.
# Reuses the llama-server binary and Qwen2.5-1.5B GGUF from /workspace/party-line (symlinked in bin/ and models/).
#   sh scripts/run_local.sh            # game on http://localhost:8091
#   PORT=8095 sh scripts/run_local.sh  # other port
set -eu
cd "$(dirname "$0")/.."
LLAMA_SERVER="${LLAMA_SERVER:-bin/llama/llama-server}"
MODEL_PATH="${MODEL_PATH:-models/llm/qwen2.5-1.5b-instruct-q4_k_m.gguf}"   # 3B: MODEL_PATH=models/llm/qwen2.5-3b-instruct-q4_k_m.gguf
LLAMA_PORT="${LLAMA_PORT:-8092}"
export LLAMA_URL="${LLAMA_URL:-http://127.0.0.1:$LLAMA_PORT}"
export PORT="${PORT:-8091}"
mkdir -p logs

if curl -fsS "$LLAMA_URL/health" >/dev/null 2>&1; then
  echo "Using llama-server already running at $LLAMA_URL"
  LLAMA_PID=""
else
  LD_LIBRARY_PATH="$(dirname "$LLAMA_SERVER")" "$LLAMA_SERVER" \
    -m "$MODEL_PATH" --host 127.0.0.1 --port "$LLAMA_PORT" \
    -c 4096 -t "${LLAMA_THREADS:-4}" --no-webui > logs/llama.log 2>&1 &
  LLAMA_PID=$!
  trap 'kill $LLAMA_PID 2>/dev/null || true' EXIT INT TERM
  i=0
  until curl -fsS "$LLAMA_URL/health" >/dev/null 2>&1; do
    i=$((i+1)); [ $i -gt 120 ] && { echo "llama-server did not start"; exit 1; }
    sleep 1
  done
fi
"${PYTHON:-python3}" app/server.py
