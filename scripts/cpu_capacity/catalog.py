"""Cross-check current public offers, measured model scopes and signed quotes without reserving."""
import argparse
import json
import subprocess
import time
from urllib.parse import urlencode


def get(path, **params):
    url = "https://coresome.eu/api/v1/public/" + path
    if params:
        url += "?" + urlencode(params)
    command = ["curl", "--max-time", "35", "-sS", "-H", "Accept: application/json", "-w", "\n%{http_code}"]
    if args.address:
        command += ["--resolve", "coresome.eu:443:" + args.address]
    response,status = subprocess.check_output(command+[url], text=True).rsplit("\n",1)
    if status != "200":
        raise RuntimeError(f"{path} returned {status}: {response[:180]}")
    return json.loads(response)


def quote(offer, count, template="ubuntu-cuda", **kwargs):
    data = get("pricing/quote", offer_id=offer["id"], gpu_count=count, template_id=template, **kwargs)
    assert len(data["quote_signature"])==64 and data["signature_expires_at"] > time.time()
    assert "selected_gpu_uuids" not in data and data["stopped_totals"]["per_hour_usd"]==0
    limits = data["resource_limits"]
    cfg = data["configuration"]
    assert limits["cpu_policy_version"] == 2 and cfg["gpu_count"]==count
    assert cfg["vcpus"] == kwargs.get("vcpus",limits["recommended_vcpus_total"])
    assert limits["minimum_vcpus_total"] <= cfg["vcpus"] <= limits["maximum_vcpus_total"]
    assert cfg["memory_gib"]==count*offer["standard_package"]["ram_gib_per_gpu"]
    return dict(cpu=cfg["vcpus"], ram_gib=cfg["memory_gib"], ssd_gib=cfg["storage_gib"],
                hourly=data["totals"]["per_hour_usd"], minimum=limits["minimum_vcpus_total"],
                maximum=limits["maximum_vcpus_total"])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--address")
    parser.add_argument("--expect-gpus", type=int, help="Require a complete idle fleet of this size.")
    args=parser.parse_args()
    status=get("status")
    offers=get("offers")["offers"]
    models=get("models")["models"]
    report={"checked_at":status["checked_at"],"available":status["fleet"]["currently_available_gpus"],
            "qualified":status["fleet"]["hardware_qualified_gpus"],"offers":[]}
    if args.expect_gpus is not None and not (
        report["available"] == report["qualified"] == args.expect_gpus
        and sum(o["max_gpu_count"] for o in offers) == args.expect_gpus
    ):
        raise RuntimeError("The live fleet is not fully available. Recheck current restrictions.")
    for offer in offers:
        n = offer["max_gpu_count"]
        assert n and offer["supported_gpu_counts"]==list(range(1,n+1))
        row = dict(model=offer["model"],location=offer["location"],gpus=n,full=quote(offer,n),
                   single=quote(offer,1),variants={},applications=[])
        for cpu in (4,6,8,12):
            if row["single"]["minimum"] <= cpu <= row["single"]["maximum"]:
                item = quote(offer,1,vcpus=cpu)
                assert item["hourly"] == row["single"]["hourly"]
                row["variants"][cpu] = item["hourly"]
        configurations = [c for m in models for c in m.get("configurations",[])
                          if c["offer_id"]==offer["id"] and c.get("available") and c.get("configuration_id")]
        row["model_configurations_available"]=len(configurations)
        for c in configurations[:1]:
            quoted=quote(offer,c["gpu_count"],c["template_id"],model_configuration_id=c["configuration_id"])
            assert quoted["cpu"]==c["included_vcpus"]
            row["applications"].append(dict(template=c["template_id"], **quoted))
        report["offers"].append(row)
        print(json.dumps(row),flush=True)
    assert sum(x["gpus"] for x in report["offers"])==report["available"]==report["qualified"]
    final=get("status")
    report.update(finished_at=final["checked_at"], confirmed_available=final["fleet"]["currently_available_gpus"])
    assert report["confirmed_available"] == report["available"]
    print(json.dumps(report),flush=True)
