from __future__ import annotations

import hashlib
import re
import secrets
import ssl
import threading
from pathlib import Path

from .common import run


HOST_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,63}$")


class PKIError(RuntimeError):
    pass


def certificate_fingerprint_pem(cert_pem: str) -> str:
    try:
        der = ssl.PEM_cert_to_DER_cert(cert_pem)
    except ValueError as error:
        raise PKIError("invalid PEM certificate") from error
    return hashlib.sha256(der).hexdigest()


class Phase1PKI:
    def __init__(self, config: dict[str, str]) -> None:
        self.ca_cert = Path(config["ca_cert"])
        self.ca_key = Path(config["ca_key"])
        self.server_cert = Path(config["server_cert"])
        self.server_key = Path(config["server_key"])
        self.lock = threading.Lock()
        for path in (self.ca_cert, self.ca_key, self.server_cert, self.server_key):
            if not path.is_file():
                raise PKIError(f"missing PKI material: {path}")

    def validate_csr(self, csr_pem: str, host_id: str) -> None:
        if not HOST_ID_RE.fullmatch(host_id):
            raise PKIError("invalid host_id")
        if "PRIVATE KEY" in csr_pem or len(csr_pem) > 32768:
            raise PKIError("invalid CSR payload")
        temporary = self.ca_key.parent / f".csr-{secrets.token_hex(8)}"
        try:
            temporary.write_text(csr_pem, encoding="utf-8")
            verify = run(
                ["openssl", "req", "-in", str(temporary), "-noout", "-verify"],
                timeout=10,
            )
            if verify.returncode != 0:
                raise PKIError("CSR signature verification failed")
            subject = run(
                [
                    "openssl",
                    "req",
                    "-in",
                    str(temporary),
                    "-noout",
                    "-subject",
                    "-nameopt",
                    "RFC2253",
                ],
                timeout=10,
            )
            expected = f"subject=CN={host_id}"
            if subject.returncode != 0 or subject.stdout.strip() != expected:
                raise PKIError("CSR subject must contain only CN equal to host_id")
        finally:
            temporary.unlink(missing_ok=True)

    def sign_agent_csr(self, csr_pem: str, host_id: str) -> tuple[str, str]:
        self.validate_csr(csr_pem, host_id)
        with self.lock:
            temporary = self.ca_key.parent / f".enroll-{secrets.token_hex(8)}"
            temporary.mkdir(mode=0o700)
            try:
                csr = temporary / "agent.csr"
                cert = temporary / "agent.crt"
                extensions = temporary / "extensions.cnf"
                csr.write_text(csr_pem, encoding="utf-8")
                extensions.write_text(
                    "\n".join(
                        [
                            "basicConstraints=critical,CA:FALSE",
                            "keyUsage=critical,digitalSignature,keyEncipherment",
                            "extendedKeyUsage=clientAuth",
                            f"subjectAltName=DNS:{host_id}",
                            "",
                        ]
                    ),
                    encoding="utf-8",
                )
                serial = str((secrets.randbits(126) | 1))
                result = run(
                    [
                        "openssl",
                        "x509",
                        "-req",
                        "-in",
                        str(csr),
                        "-CA",
                        str(self.ca_cert),
                        "-CAkey",
                        str(self.ca_key),
                        "-set_serial",
                        serial,
                        "-days",
                        "825",
                        "-sha256",
                        "-extfile",
                        str(extensions),
                        "-out",
                        str(cert),
                    ],
                    timeout=20,
                )
                if result.returncode != 0:
                    raise PKIError(
                        f"certificate signing failed: {result.stderr.strip()}"
                    )
                cert_pem = cert.read_text(encoding="utf-8")
                return cert_pem, certificate_fingerprint_pem(cert_pem)
            finally:
                for child in temporary.iterdir():
                    child.unlink(missing_ok=True)
                temporary.rmdir()

    def ca_pem(self) -> str:
        return self.ca_cert.read_text(encoding="utf-8")

