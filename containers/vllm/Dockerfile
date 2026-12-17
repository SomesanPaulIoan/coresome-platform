FROM vllm/vllm-openai@sha256:d825baf9ce4b1b6bfc5ecc7b79880c7e6748c65a72d697ce3d47607aafa84c6e

USER root

# The Coresome entrypoint is a hardened sshd. Keep the upstream vLLM image
# immutable and add only the SSH-compatible runtime dependency.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates openssh-server \
 && rm -f /etc/ssh/ssh_host_* \
 && rm -rf /var/lib/apt/lists/* \
 && mkdir -p /run/sshd /workspace \
 && chmod 0755 /run/sshd

WORKDIR /workspace
