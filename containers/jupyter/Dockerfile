ARG BASE_IMAGE=coresome/pytorch-cuda:phase3d
FROM ${BASE_IMAGE}

ARG TEMPLATE_VERSION=phase3d

COPY containers/jupyter/jupyter_server_config.py /etc/jupyter/jupyter_server_config.py
COPY containers/jupyter/examples /opt/coresome/examples
COPY examples /opt/coresome/examples

LABEL org.opencontainers.image.title="Coresome JupyterLab" \
      org.opencontainers.image.version="${TEMPLATE_VERSION}" \
      org.coresome.template="jupyterlab" \
      org.coresome.template.version="${TEMPLATE_VERSION}" \
      org.coresome.cuda.version="12.8"

WORKDIR /workspace

