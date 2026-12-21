ARG BASE_IMAGE=coresome/cuda-ubuntu:phase2b2
FROM ${BASE_IMAGE}

ARG TEMPLATE_VERSION=phase3b
ARG OLLAMA_VERSION=v0.40.24
ARG OLLAMA_SHA256=0c19ca9dd31b1c942442ddbe2eb901a9961ee55d127e3d0828f34cb4beef2245

ENV OLLAMA_HOST=127.0.0.1:11434 \
    OLLAMA_MODELS=/workspace/ollama/models \
    OLLAMA_KEEP_ALIVE=5m

RUN apt-get update \
 && apt-get install -y --no-install-recommends zstd \
 && rm -rf /var/lib/apt/lists/* \
 && curl -fsSL "https://github.com/ollama/ollama/releases/download/${OLLAMA_VERSION}/ollama-linux-amd64.tar.zst" \
      -o /tmp/ollama.tar.zst \
 && printf '%s  %s\n' "${OLLAMA_SHA256}" /tmp/ollama.tar.zst | sha256sum -c - \
 && tar --zstd -xf /tmp/ollama.tar.zst -C /usr \
 && rm -f /tmp/ollama.tar.zst \
 && (test -x /usr/bin/ollama || test -x /usr/local/bin/ollama) \
 && curl -fsSL "https://raw.githubusercontent.com/ollama/ollama/${OLLAMA_VERSION}/LICENSE" \
      -o /usr/share/doc/ollama-LICENSE

COPY coresome/application_server.py /opt/coresome/application_server.py
RUN chmod 0444 /opt/coresome/application_server.py

LABEL org.opencontainers.image.title="Coresome Ollama" \
      org.opencontainers.image.version="${TEMPLATE_VERSION}" \
      org.coresome.template="ollama" \
      org.coresome.template.version="${TEMPLATE_VERSION}" \
      org.coresome.ollama.version="${OLLAMA_VERSION}" \
      org.coresome.cuda.version="12.8.1"

WORKDIR /workspace
