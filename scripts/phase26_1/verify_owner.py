"""Run the browser lifecycle against disposable fixtures and a capture-only mail transport."""
import json
import os
import re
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

    # Exercise the actual outbox renderer. Only the local, capture-only transport
    # sees the one-time fragments, never the browser recording or test logs.
    mail = service.transactional_email
    delivery = threading.Lock()

    class Local(Handler):
        def do_POST(self):
            super().do_POST()
            with delivery:
                mail.process_due()
                for message in mail._transport_override.messages:
                    if message["Subject"] == "New verified Founding Beta request":
                        assert message["To"] == fixture.admin["email"]
                        assert message["Reply-To"] == "qa-beta@example.test"
                        preview = private / "fixture-owner.html"
                        if not preview.exists():
                            preview.write_text(message.get_body(preferencelist=("html",)).get_content())
                        continue
                    if message["To"] != "qa-beta@example.test":
                        continue
                    body = message.get_body(preferencelist=("plain",)).get_content()
                    for kind, code in re.findall(r"#(verify|withdraw|invite|token)=([a-zA-Z0-9._-]+)", body):
                        path = private / ("fixture-" + kind)
                        if not path.exists():
                            path.write_text(code)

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
                           cwd=ROOT, timeout=180, check=True)
            with discovery.transaction() as db:
                rows = db.execute("SELECT entry_type,amount_units FROM promotional_credit_ledger").fetchall()
                assert [tuple(row) for row in rows] == [("GRANT", 1_000_000_000)]
                assert db.execute("SELECT COUNT(*) FROM early_requests").fetchone()[0] == 0
                assert not db.execute("SELECT 1 FROM deployments").fetchone()
                assert sum(m["Subject"] == "New verified Founding Beta request"
                           for m in mail._transport_override.messages) == 1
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
