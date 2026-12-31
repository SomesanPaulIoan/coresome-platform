"""Reconcile the approved pilot and separately witnessed return to mining."""
import argparse
from datetime import datetime
from decimal import Decimal
import json
from pathlib import Path

from scripts.phase298.reconcile import account
from scripts.phase299.telemetry import ALIAS
from scripts.phase299.trials import HOSTS, PREFIX, SESSION_CEILING


def witness(directory):
    start = json.loads((directory/"start/rig3.json").read_bytes())
    proof = start["boards"][ALIAS]
    confirm = json.loads((directory/"after-restart.json").read_bytes())
    board = confirm["boards"][ALIAS]
    assert start["host"] == board["host"] == "rig3"
    assert proof["role"] == "mining" and proof["miner"] == board["miner"] and proof["miner"]
    assert proof["sole_visible_uuid"] and proof["sole_cuda_miner"] and proof["cuda_clients"] == 1
    assert proof["starts"] == 1 and not proof["stops"] and not proof["isolate"]
    assert proof["minimum"] == proof["enforced"] == float(board["limit"]) == 252
    assert not board["claimed"] and not board["orphan"] and float(board["hashrate"]) > 0
    assert datetime.fromisoformat(confirm["utc"]).timestamp() >= proof["sample_at"]
    return {ALIAS: proof["miner"]}


def close(root, directory):
    result = account(root, directory/"before.json", prefix=PREFIX, opening=Decimal("9.26"),
                     recovered=witness(directory))
    result["pilot_usd"] = "7.60"
    result["above_pilot_usd"] = str(max(Decimal(0),Decimal(result["internal_usd"])-Decimal("7.60")))
    seconds = {rig: Decimal(0) for rig in HOSTS}
    for path in sorted(root.glob("rig*/trial.json")):
        r = json.loads(path.read_bytes())
        node = r["rig"]
        count, price = HOSTS[node]
        run = result["runs"][path.parent.name]
        assert node == path.parent.name.split("-")[0] and run["boards"] == count
        assert price == Decimal(run["hourly"]) and ALIAS not in r["devices"]
        assert run["unaffected"] == {"rig1": 3, "rig2": 1, "rig4": 0}[node]
        assert run["restored"] and run["storage_released"]
        assert run["closed"] == len(r["intervals"])
        assert abs(sum(i["seconds"] for i in r["intervals"])-r["ready_seconds"]) < .0001
        seconds[node] += Decimal(str(r["ready_seconds"]))
        run["mode"] = r["mode"]
    assert all(t <= (3000 if rig=="rig1" else SESSION_CEILING) for rig,t in seconds.items())
    result["ready_seconds"] = {k:str(v) for k,v in seconds.items()}
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("trials","directory","out"):
        p.add_argument(key, type=Path)
    args = p.parse_args()
    if not __debug__:
        p.error("Assertions required")
    result = close(args.trials, args.directory)
    args.out.write_text(json.dumps(result, indent=2)+"\n")
    print({k:v for k,v in result.items() if k not in ("runs","fleet")})
    print({k:v for k,v in result["fleet"].items() if k not in ("before","after","fleet")})
    if not result["fleet"]["all_mining"] or result["fleet"]["positive_hashrates"] != 20:
        raise SystemExit("HOLD — fewer than 20 positive miners. Inspect separate claims and safety state.")
