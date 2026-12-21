ARG BASE_IMAGE=coresome/developer-base-cuda128:phase2b2
FROM ${BASE_IMAGE}

ARG TEMPLATE_VERSION=phase2b2

ENV PYTHONDONTWRITEBYTECODE=1
ENV PIP_DISABLE_PIP_VERSION_CHECK=1

COPY containers/pytorch/requirements.txt /tmp/requirements.txt

RUN python3 -m pip install --break-system-packages --no-cache-dir \
      torch==2.10.0 \
      torchvision==0.25.0 \
      torchaudio==2.10.0 \
      --index-url https://download.pytorch.org/whl/cu128 \
 && python3 -m pip install --break-system-packages --no-cache-dir \
      -r /tmp/requirements.txt \
 && python -c "import torch, torchvision, numpy, scipy, pandas, transformers; print(torch.__version__, torch.version.cuda)" \
 && python3 -m venv --system-site-packages /tmp/coresome-pytorch-env-check \
 && /tmp/coresome-pytorch-env-check/bin/python -c "import torch, numpy, transformers" \
 && rm -rf /tmp/coresome-pytorch-env-check /tmp/requirements.txt

COPY containers/pytorch/inference_bench.py /opt/coresome/inference_bench.py
COPY containers/pytorch/distributed_bench.py /opt/coresome/distributed_bench.py
COPY examples /opt/coresome/examples

LABEL org.opencontainers.image.title="Coresome PyTorch + CUDA" \
      org.opencontainers.image.version="${TEMPLATE_VERSION}" \
      org.coresome.template="pytorch-cuda" \
      org.coresome.template.version="${TEMPLATE_VERSION}" \
      org.coresome.cuda.version="12.8" \
      org.coresome.pytorch.version="2.10.0"

WORKDIR /workspace

