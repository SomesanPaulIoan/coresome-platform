FROM nvidia/cuda:12.4.1-runtime-ubuntu22.04

ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONDONTWRITEBYTECODE=1

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      ca-certificates \
      curl \
      iproute2 \
      openssh-server \
      procps \
      python3 \
      python3-pip \
 && rm -f /etc/ssh/ssh_host_* \
 && rm -rf /var/lib/apt/lists/* \
 && mkdir -p /workspace /run/sshd /opt/coresome

COPY containers/base/cuda_probe.py /opt/coresome/cuda_probe.py

WORKDIR /workspace

