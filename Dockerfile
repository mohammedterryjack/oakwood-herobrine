# Oakwood: Herobrine? (Tiny Town - The Herobrine Incident) - Holiday Pi Bake Off
# Multi-arch: linux/arm64 (Raspberry Pi 5) and linux/amd64.
#
#   docker build -t tiny-town .
#   docker run --rm -p 8090:8090 tiny-town
#
# With the Nextion NX3224K024 touchscreen (shows up as /dev/ttyUSB0). Add -e NEXTION_BAUD=921600 to try a faster baud:
#   docker run --rm -p 8090:8090 --device /dev/ttyUSB0 tiny-town
#   (add NEXTION_PORT=/dev/ttyACM0 if it enumerates as ttyACM; NEXTION_BAUD=115200 default)
#
# The Qwen2.5-1.5B-Instruct GGUF (~1.1 GB) is downloaded at build time, or you can
# mount your own:  -e MODEL_PATH=/models/my.gguf -v /path/to/models:/models
FROM python:3.12-slim-trixie

ARG TARGETARCH
ARG LLAMA_BUILD=b13584
ARG MODEL_URL=https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MODEL_PATH=/app/models/llm/qwen2.5-1.5b-instruct-q4_k_m.gguf \
    LLAMA_URL=http://127.0.0.1:8092 \
    LLAMA_THREADS=4 \
    PORT=8090

RUN apt-get update \
 && apt-get install -y --no-install-recommends curl ca-certificates libgomp1 \
 && rm -rf /var/lib/apt/lists/*

# llama.cpp prebuilt CPU binaries (pinned build)
RUN set -eux; \
    case "$TARGETARCH" in \
      arm64) A=arm64 ;; \
      amd64) A=x64 ;; \
      *) echo "unsupported arch $TARGETARCH" >&2; exit 1 ;; \
    esac; \
    curl -fsSL --retry 4 -o /tmp/llama.tgz \
      "https://github.com/ggml-org/llama.cpp/releases/download/${LLAMA_BUILD}/llama-${LLAMA_BUILD}-bin-ubuntu-${A}.tar.gz"; \
    mkdir -p /opt/llama && tar -xzf /tmp/llama.tgz -C /opt/llama --strip-components=1 && rm /tmp/llama.tgz; \
    ln -s /opt/llama/llama-server /usr/local/bin/llama-server; \
    echo "/opt/llama" > /etc/ld.so.conf.d/llama.conf && ldconfig

WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN pip install -r /app/requirements.txt

RUN mkdir -p /app/models/llm && curl -fL --retry 4 -o "$MODEL_PATH" "$MODEL_URL"

COPY app /app/app
COPY scripts/entrypoint.sh /app/scripts/entrypoint.sh
RUN chmod +x /app/scripts/entrypoint.sh

EXPOSE 8090
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s \
  CMD curl -fsS http://127.0.0.1:8090/health || exit 1

ENTRYPOINT ["/app/scripts/entrypoint.sh"]
