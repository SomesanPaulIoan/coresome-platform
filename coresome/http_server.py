from __future__ import annotations

import threading
from http.server import ThreadingHTTPServer
from typing import Any


class BoundedThreadingHTTPServer(ThreadingHTTPServer):
    """Threaded HTTP server with a hard request-concurrency ceiling."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        address: tuple[str, int],
        handler: type,
        context: dict[str, Any],
    ) -> None:
        self.context = context
        config = context.get("config") if isinstance(context, dict) else None
        config = config if isinstance(config, dict) else {}
        try:
            maximum = int(config.get("max_connections", 64))
        except (TypeError, ValueError):
            maximum = 64
        try:
            backlog = int(config.get("listen_backlog", 128))
        except (TypeError, ValueError):
            backlog = 128
        self.connection_slots = threading.BoundedSemaphore(
            max(1, min(512, maximum))
        )
        self.request_queue_size = max(16, min(1024, backlog))
        super().__init__(address, handler)

    def process_request(self, request, client_address) -> None:
        if not self.connection_slots.acquire(blocking=False):
            try:
                request.sendall(
                    b"HTTP/1.1 503 Service Unavailable\r\n"
                    b"Content-Length: 0\r\nConnection: close\r\n\r\n"
                )
            except OSError:
                pass
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.connection_slots.release()
            raise

    def process_request_thread(self, request, client_address) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.connection_slots.release()
