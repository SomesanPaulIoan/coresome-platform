"""Count saved application types under a read-only transaction. Output contains no identifiers."""
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from commercial.service import _saved_product


def audit():
    import psycopg
    from psycopg.rows import dict_row

    totals = Counter()
    with psycopg.connect(Path("/etc/coresome-commercial/postgres.dsn").read_text().strip(),
                         row_factory=dict_row) as db:
        db.execute("SET TRANSACTION READ ONLY")
        for row in db.execute(
            "SELECT host_id,template_id,model_id,qualification_json,model_snapshot_json FROM deployments "
            "WHERE template_id IN ('comfyui-image','comfyui-video')"
        ):
            totals[_saved_product(row)["id"]] += 1
    return dict(totals)


if __name__ == "__main__":
    print(json.dumps(audit()))
