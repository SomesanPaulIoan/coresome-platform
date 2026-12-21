ARG BASE_IMAGE=coresome/pytorch-cuda:phase2b2
FROM ${BASE_IMAGE}

ARG TEMPLATE_VERSION=phase3d

ENV PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    LD_LIBRARY_PATH=/usr/local/cuda/lib64:/usr/local/lib/python3.12/dist-packages/nvidia/cudnn/lib:/usr/local/lib/python3.12/dist-packages/nvidia/cublas/lib

COPY containers/audio/requirements.txt /tmp/audio-requirements.txt
RUN python3 -m pip install --break-system-packages --no-cache-dir \
      -r /tmp/audio-requirements.txt \
 && python3 -m pip check \
 && python3 -c "import faster_whisper, ctranslate2, av, onnxruntime; print(ctranslate2.__version__)" \
 && rm -f /tmp/audio-requirements.txt

LABEL org.opencontainers.image.title="Coresome Audio Transcription" \
      org.opencontainers.image.version="${TEMPLATE_VERSION}" \
      org.coresome.template="audio-transcribe" \
      org.coresome.template.version="${TEMPLATE_VERSION}" \
      org.coresome.cuda.version="12.8" \
      org.coresome.faster-whisper.version="1.2.1"

WORKDIR /workspace
