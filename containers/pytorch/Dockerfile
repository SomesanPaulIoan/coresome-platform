FROM coresome/cuda-ubuntu:phase1

ENV PIP_NO_CACHE_DIR=1
ENV PYTHONDONTWRITEBYTECODE=1

RUN python3 -m pip install --upgrade pip \
 && python3 -m pip install \
      torch==2.5.1 \
      --index-url https://download.pytorch.org/whl/cu124

COPY containers/pytorch/inference_bench.py /opt/coresome/inference_bench.py
COPY containers/pytorch/distributed_bench.py /opt/coresome/distributed_bench.py

WORKDIR /workspace

