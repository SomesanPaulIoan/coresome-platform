ARG UPSTREAM_IMAGE=vllm/vllm-openai@sha256:d825baf9ce4b1b6bfc5ecc7b79880c7e6748c65a72d697ce3d47607aafa84c6e
FROM ${UPSTREAM_IMAGE}

USER root
ARG TEMPLATE_VERSION=phase2b2

# The Coresome entrypoint is a hardened sshd. Keep the upstream vLLM image
# immutable, apply its available distro security updates, and add only the
# SSH-compatible runtime dependency.
RUN apt-get update \
 && apt-get upgrade -y \
 && apt-get install -y --no-install-recommends ca-certificates openssh-server \
 && rm -f /etc/ssh/ssh_host_* \
 && rm -rf /var/lib/apt/lists/* \
 && ln -sfn /usr/bin/python3 /usr/local/bin/python \
 && mkdir -p /run/sshd /workspace \
 && chmod 0755 /run/sshd

# Remediate runtime Python findings and remove two unused, internally
# inconsistent OpenTelemetry beta distributions. The NCCL pin matches
# PyTorch's declared requirement and the library version PyTorch reports.
# Keep pip at the same reviewed 25.1.1 release as the developer base: pip
# 26.x embeds a build-time CycloneDX file that misreports vendored packages
# as runtime packages and caused false HIGH findings in Trivy.
RUN python3 -m pip install --break-system-packages --no-cache-dir \
      dnspython==2.9.2 \
      msgpack==1.2.4 \
      setuptools==80.10.2 \
      urllib3==2.8.0 \
      nvidia-nccl-cu13==2.30.7 \
 && python3 -m pip uninstall -y --break-system-packages \
      opentelemetry-exporter-otlp-common \
      opentelemetry-exporter-http-transport \
 && python3 -m pip install --break-system-packages --no-cache-dir \
      pip==25.1.1 \
 && python3 -m pip check

LABEL org.opencontainers.image.title="Coresome vLLM Inference" \
      org.opencontainers.image.version="${TEMPLATE_VERSION}" \
      org.coresome.template="vllm-cuda" \
      org.coresome.template.version="${TEMPLATE_VERSION}" \
      org.coresome.cuda.version="13.0" \
      org.coresome.vllm.version="0.33.0"

WORKDIR /workspace
