ARG BASE_IMAGE=coresome/pytorch-cuda:phase2b2
FROM ${BASE_IMAGE}

ARG TEMPLATE_VERSION=phase3b
ARG COMFYUI_COMMIT=3345662d7ab15b79fad722a618152b8d3d4dc7a7

ENV PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    COMFYUI_BASE_DIRECTORY=/workspace/ComfyUI

RUN git clone https://github.com/comfyanonymous/ComfyUI.git /opt/ComfyUI \
 && cd /opt/ComfyUI \
 && git checkout --detach "${COMFYUI_COMMIT}" \
 && test "$(git rev-parse HEAD)" = "${COMFYUI_COMMIT}" \
 && rm -rf .git .github

COPY containers/comfyui/requirements.txt /tmp/comfyui-requirements.txt
RUN python3 -m pip install --break-system-packages --no-cache-dir \
      -r /tmp/comfyui-requirements.txt \
 && python3 -m pip check \
 && python3 -c "import torch, aiohttp, alembic, av, einops; print(torch.__version__)" \
 && rm -f /tmp/comfyui-requirements.txt

COPY coresome/application_server.py /opt/coresome/application_server.py
RUN chmod 0444 /opt/coresome/application_server.py

LABEL org.opencontainers.image.title="Coresome ComfyUI" \
      org.opencontainers.image.version="${TEMPLATE_VERSION}" \
      org.coresome.template="comfyui" \
      org.coresome.template.version="${TEMPLATE_VERSION}" \
      org.coresome.comfyui.commit="${COMFYUI_COMMIT}" \
      org.coresome.cuda.version="12.8" \
      org.coresome.pytorch.version="2.10.0"

WORKDIR /workspace
