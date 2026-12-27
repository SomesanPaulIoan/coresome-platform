# Test only. The runner mounts an empty per-run tmpfs and uses a Unix socket.
FROM postgres:17-alpine@sha256:84962f84a57fd2e6333de040999ad81cb6497e10bbf428579955fec06c5db325
COPY *.apk /tmp/
RUN apk --no-network add /tmp/*.apk && rm /tmp/*.apk /usr/local/bin/gosu
USER postgres
ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["postgres", "-c", "listen_addresses="]
