ARG CREATOR_BASE
FROM ${CREATOR_BASE} AS dependencies

COPY wheelhouse/ /tmp/voice-wheelhouse/
RUN /usr/bin/python3 -m pip install --no-deps --no-index --require-hashes \
      --find-links=/tmp/voice-wheelhouse --target=/opt/coresome/voice-python \
      --requirement=/tmp/voice-wheelhouse/requirements.txt

FROM ${CREATOR_BASE}

COPY --from=dependencies /opt/coresome/voice-python/ /opt/coresome/voice-python/
COPY voices/ /opt/coresome/voices/
COPY corresponding-source/ /opt/coresome/voice-source/
