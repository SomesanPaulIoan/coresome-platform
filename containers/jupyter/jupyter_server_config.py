from __future__ import annotations

# Jupyter is not an exposed ingress in the current platform. Binding to
# loopback and disabling remote access keeps any manually started server inside
# the workload container. Browser access remains gated until an authenticated
# private ingress is designed and approved.
c.ServerApp.ip = "127.0.0.1"  # noqa: F821
c.ServerApp.port = 8888  # noqa: F821
c.ServerApp.open_browser = False  # noqa: F821
c.ServerApp.allow_remote_access = False  # noqa: F821
c.ServerApp.root_dir = "/workspace"  # noqa: F821
