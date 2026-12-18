ARG CUDA_IMAGE=nvidia/cuda:12.4.1-devel-ubuntu22.04
FROM ${CUDA_IMAGE}

ARG TEMPLATE_VERSION=phase2b2

ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONDONTWRITEBYTECODE=1
ENV PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      bash \
      build-essential \
      ca-certificates \
      cmake \
      curl \
      dnsutils \
      file \
      gcc \
      g++ \
      git \
      git-lfs \
      iproute2 \
      iputils-ping \
      jq \
      less \
      make \
      nano \
      netcat-openbsd \
      ninja-build \
      openssh-server \
      openssh-client \
      openssl \
      pkg-config \
      procps \
      python3 \
      python3-dev \
      python3-pip \
      python3-venv \
      rsync \
      tar \
      tmux \
      traceroute \
      unzip \
      vim \
      wget \
      zip \
      xz-utils \
      zlib1g-dev \
 && rm -f /etc/ssh/ssh_host_* \
 && ln -sfn /usr/bin/pip3 /usr/local/bin/pip \
 && ln -sfn /usr/bin/python3 /usr/local/bin/python \
 && python3 -m pip install --no-cache-dir --upgrade \
      pip==25.1.1 \
      setuptools==80.9.0 \
      wheel==0.45.1 \
 && python3 -m venv /tmp/coresome-venv-check \
 && /tmp/coresome-venv-check/bin/python -m pip --version \
 && rm -rf /tmp/coresome-venv-check \
 && rm -rf /var/lib/apt/lists/* \
 && mkdir -p /workspace /run/sshd /opt/coresome \
 && chmod 0755 /run/sshd

COPY containers/base/profile.sh /etc/profile.d/coresome-dev.sh
COPY containers/base/create-ai-env.sh /usr/local/bin/coresome-new-env
COPY containers/base/cuda_probe.py /opt/coresome/cuda_probe.py
COPY examples /opt/coresome/examples

RUN chmod 0755 /usr/local/bin/coresome-new-env

LABEL org.opencontainers.image.title="Coresome Developer Base" \
      org.opencontainers.image.version="${TEMPLATE_VERSION}" \
      org.coresome.template="ubuntu-cuda" \
      org.coresome.template.version="${TEMPLATE_VERSION}" \
      org.coresome.cuda.version="12.4.1"

WORKDIR /workspace
