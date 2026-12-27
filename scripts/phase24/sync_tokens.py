"""Embed the common palette in the standalone gateway without adding an asset route."""
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[2]
for page in ("application.html", "connect.html"):
    gateway = root / "gateway/static" / page
    html = gateway.read_text()
    start = '<style id="design-tokens">'
    before, body = html.split(start)
    _, after = body.split('</style>', 1)
    updated = before + start + '\n' + (root / "web/src/tokens.css").read_text() + '</style>' + after
    if '--check' in sys.argv:
        if html != updated:
            sys.exit("Run python3 scripts/phase24/sync_tokens.py")
    else:
        gateway.write_text(updated)
