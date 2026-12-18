"""Jupyter identity provider used only inside a Coresome workload container."""

from __future__ import annotations

import hmac
from pathlib import Path

from jupyter_server.auth.identity import IdentityProvider, User
from traitlets import Bool, default


TOKEN_PATH = Path("/run/coresome/jupyter-token")
HEADER = "X-Coresome-Jupyter-Token"


class CoresomeIdentityProvider(IdentityProvider):
    """Authenticate Jupyter requests from the host-owned SSH bridge.

    The gateway never gives the per-instance secret to the browser. Only the
    container-side bridge adds this header after the browser has passed the
    gateway's account, deployment and Origin authorization.
    """

    need_token = Bool(False)

    @default("token")
    def _empty_token(self) -> str:
        # Keep the base provider's token out of JupyterLab's PageConfig.
        return ""

    @property
    def login_available(self) -> bool:
        return False

    def get_user(self, handler) -> User | None:
        try:
            expected = TOKEN_PATH.read_text(encoding="utf-8").strip()
        except OSError:
            return None
        provided = handler.request.headers.get(HEADER, "")
        if len(expected) < 32 or not hmac.compare_digest(expected, provided):
            return None
        return User(
            "coresome-customer",
            "Coresome Customer",
            "Coresome Customer",
            "CC",
            None,
            None,
        )
