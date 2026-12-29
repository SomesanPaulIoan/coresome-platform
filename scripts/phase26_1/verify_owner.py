"""Run the browser lifecycle against disposable fixtures and a capture-only mail transport."""
from contextlib import closing
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from commercial.security import generate_totp_secret, hash_password, totp_code
from commercial.server import CommercialHTTPServer, Handler
from test_discovery import CommercialFixture, campaign, owner_fixture


def run(fixture, private):
    service, config = fixture.service, fixture.config
    discovery = owner_fixture(fixture)
    campaign(fixture)
    secret, password = generate_totp_secret(), secrets.token_urlsafe(27) + "3aA!"
    with discovery.transaction() as db:
        db.execute("UPDATE users SET mfa_secret=?,password_hash=? WHERE id=?",
                   (secret, hash_password(password), fixture.admin["id"]))

    class Local(Handler):
        def do_POST(self):
            super().do_POST()
            if self.path == "/api/v1/public/early-access":
                with closing(service._connection()) as db:
                    row = db.execute("SELECT id FROM early_requests WHERE state='new'").fetchone()
                if row:
                    code = discovery.links("early_verify", row["id"])["verify"]
                    (private / "fixture-verify").write_text(code)

    with CommercialHTTPServer(("127.0.0.1", 0), Local, {"service": service, "config": config}) as server:
        origin = "http://127.0.0.1:" + str(server.server_port)
        config.update(public_origin=origin, cookie_secure=False, static_dir=str(ROOT / "web/dist"))
        login = service.login(dict(email=fixture.admin["email"], password=password, mfa_code=totp_code(secret)))
        (private / "fixture-auth").write_text(json.dumps({
            config["session_cookie"]: login["session_token"], config["csrf_cookie"]: login["csrf_token"]
        }))
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            subprocess.run(["node", "web/e2e/discovery-owner.mjs", origin, str(private)],
                           cwd=ROOT, timeout=150, check=True)
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    os.umask(0o077)
    f = CommercialFixture()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            run(f, Path(tmp))
    finally:
        f.close()
