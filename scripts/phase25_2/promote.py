"""Promote two tested single-device profiles to the existing campaign, or restore the pre-QA grants."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.phase25_2.release import (qa, policies, profiles, same, caps, idle, workspace, site,
                                        digest, EDGE, commercial)
from scripts.phase25_2.catalog import PREFIX, original, evidence_for
from scripts.phase25_1.activate_editor import check_trials

EVIDENCE=ROOT/"docs/evidence/phase25-2"


def read(name):
    return json.loads((EVIDENCE/(name+".json")).read_bytes())


def promoted(original_config):
    """Use only the original allowlists and retain the standalone transfer path."""
    result={}
    for role,raw in original_config.items():
        data=json.loads(raw)
        for key,scopes in (("creator_editor",caps.ESSENTIAL_16),("creator_portability",
                            (*caps.ESSENTIAL_16,caps.ESSENTIAL_4090,*caps.PRO_WORKSPACES))):
            if key not in data:
                continue
            existing=data[key]["profiles"]
            for row in profiles(scopes):
                if row not in existing:
                    existing.append(row)
        result[role]=(json.dumps(data,indent=2)+"\n").encode()
    return result


def trials(rows):
    required={("RTX 4080 SUPER",1),("RTX 4090",1),("RTX 5080",1),("RTX 4090",4),("RTX 5080",5)}
    if not rows or any(t["open_usage_usd"] or t["final_state"]!="TERMINATED" for t in rows):
        raise RuntimeError("Reconcile all trials.")
    good=[t for t in rows if t.get("recovered_identical") and t.get("archive") and t.get("signed")
          and t.get("launches")==1 and t.get("editor")==caps.EDITOR_RELEASE and t.get("ready_intervals")==2
          and t.get("verified_1080p") and t.get("validated_library") and not t.get("failed_stage")
          and len(t["voices"])==5 and t["archive"]["items"]>1 and t["archive"]["files"]>=4]
    if required!={(t["gpu"],t["count"]) for t in good}:
        raise RuntimeError("Missing complete production admission, archive and byte recovery.")
    for count,minimum,maximum in [(1,20,30),(4,30,60)]:
        if not any(t["count"]==count and (count==4 or t["gpu"]=="RTX 4080 SUPER")
                   and minimum<=t["duration"]<=maximum and t["decoded"]["score.wav_correlation"]>.025
                   and t["decoded"]["surf.wav_correlation"]>.025 for t in good):
            raise RuntimeError("Both original films must pass media acceptance.")
    routes=set()
    for t in good:
        for data in (t.get("transfer"),t.get("additional_transfer")):
            if not data:
                continue
            if (not all(data.get(k) for k in ("identical_media","identical_edit","editable"))
                    or data["to"]!=t["gpu"]):
                raise RuntimeError("Verify the restored media and edit decisions.")
            sources=[s for s in good if s["archive"]["sha256"]==data["source"] and
                     s["gpu"]==data["from"] and (s["count"],t["count"]) in ((1,1),(4,5))]
            if len(sources)!=1 or any(sources[0]["archive"].get(k)!=data.get(k)
                                      for k in ("files","items","delivery")):
                raise RuntimeError("Unmatched transfer proof.")
            source=sources[0]
            if source["archive"].get("delivery"):
                if not (data.get("audio_recipes")==source["archive"].get("audio_recipes")==2
                        and any(j["file"]=="Film.mp4" and j["sha256"]==data["delivery"] for j in source["jobs"])):
                    raise RuntimeError("Verify the linked audio settings and complete export.")
            routes.add((data["from"],t["count"],data["to"]))
    if not {("RTX 4090",5,"RTX 5080"),("RTX 4080 SUPER",1,"RTX 5080"),("RTX 4090",1,"RTX 5080"),
            ("RTX 4080 SUPER",1,"RTX 4090")}<=routes or not any(
                t.get("foreign_denied") in (400,403,404,409,422) for t in good):
        raise RuntimeError("Review same-owner migration and account denial.")
    if not any(t.get("additional_transfer",{}).get("delivery") and
               {"alternate-score.wav","alternate-surf.wav"}.issubset(j["file"] for j in t["jobs"])
               for t in good if t.get("additional_transfer")):
        raise RuntimeError("Verify the new archive reader and independent audio regeneration.")
    return len(good)


def evidence():
    check_trials()
    records=read("production-browser")
    runs=trials(records)
    accounts=read("reconciliation")
    if ({a["qa"] for a in accounts}!={"a","b"} or any(a["open_usage_usd"] or a["billable_reservations"] for a in accounts)
            or sum(a["trials"] for a in accounts)!=len(records)):
        raise RuntimeError("Check authorized QA balances.")
    quotes=read("quotes-refined")
    if not quotes["authenticated"] or quotes["submitted"] or quotes["candidate_bundle"]:
        raise RuntimeError("Verify signed customer prices.")
    for width in (390,1440):
        for scope in (*caps.ESSENTIAL_16,caps.ESSENTIAL_4090,*caps.PRO_WORKSPACES):
            if not any(r.get("signed") and r["width"]==width and r["hardware"]==f"{scope.count} × {scope.gpu}"
                       and r["package"]["ram_mb"]>=scope.memory_mb and r["package"]["cpu"]>=scope.vcpus
                       and (scope.count==1 or " + " in r["model"])
                       and any(t["rate"]==r["rate"] and t["gpu"]==scope.gpu and t["count"]==scope.count
                               for t in records) for r in quotes["results"]):
                raise RuntimeError("Review production quote and RAM allowance.")
    for s in caps.ESSENTIAL_16:
        original(s)
        evidence_for(s)
    for rig in ("rig1","rig2","rig3"):
        for key in ("live-","port-live-"):
            agent=read(key+rig)
            if not (agent["activated"] and agent["agent_online"] and agent["power_limits_unchanged"]):
                raise RuntimeError("Verify release and power policy.")
    for key in ("d4bd50","dda993"):
        result=read("assess-"+key)
        if result["blocked"] or result["image_id"] not in (caps.WAN_IMAGE,caps.VOICE_IMAGE):
            raise RuntimeError("Complete the installed image assessment.")
    fleet=read("recovered")
    if any(fleet[k] for k in ("gpu_claims","orphan_claims","test_gpu_claims","open_test_usage_intervals",
                               "test_storage_allocations_not_released","overlapping_test_usage_intervals")):
        raise RuntimeError("Check fleet recovery and accounting.")
    return runs


def versions(evidence_name="refine-activate"):
    base=read(evidence_name)
    web=site.docs.CURRENT.resolve(strict=True)
    edge=(EDGE.GATEWAY/"current").resolve(strict=True)
    if web.name!=base["web"] or edge.name!=base["gateway"] or any(
            digest((edge if f.startswith("gateway/") else web)/f)!=v for f,v in base["sha256"].items()):
        raise RuntimeError("Check deployed release identities.")
    return dict(web=web.name,gateway=edge.name)


def catalog_ready():
    n=commercial.psql(f"""SELECT count(*) FROM model_configurations c JOIN model_runtime_qualifications r
        ON c.id=r.configuration_id WHERE c.id IN ('{PREFIX}rig1','{PREFIX}rig3') AND c.active=1 AND r.active=1
        AND c.gpu_count=1 AND r.gpu_count=1 AND c.host_id=r.host_id AND c.gpu_model=r.gpu_model
        AND c.qualification_json::jsonb->>'suite'='phase252' AND r.evidence_json::jsonb->>'suite'='phase252'
        AND r.registry_digest='{caps.WAN_IMAGE}' AND r.min_memory_mb=16384 AND r.min_vcpus=7;""")
    if n!="2":
        raise RuntimeError("Review the installed catalog rows.")


def apply(action):
    original_config,_,pilot=policies()
    target=promoted(original_config)
    expected=target if action in ("verify","revert") else pilot
    same(expected)
    result=dict(operation=action,**versions(),**qa.health(),backup=site.verify_backup())
    if action not in ("close","revert"):
        result["accepted_trials"]=evidence()
        catalog_ready()
    else:
        target=original_config
    if action=="check":
        return result
    if action!="verify":
        idle()
        protected=workspace.protected_state()
        if len(protected[0])<4:
            raise RuntimeError("Verify protected service identities.")
        changed=[]
        try:
            for role in ("commercial","gateway"):
                idle()
                changed.append(role)
                qa.install(role,expected[role],target[role])
            result.update(qa.health())
            same(target)
            if (workspace.protected_state()!=protected or policies()[0]!=original_config
                    or versions()["web"]!=result["web"]):
                raise RuntimeError("Service state or authorization changed.")
            result["protected_state_preserved"]=True
        except BaseException:
            for role in reversed(changed):
                if qa.PATHS[role].read_bytes()==target[role]:
                    qa.install(role,target[role],expected[role])
            raise
    config=json.loads(target["commercial"])
    return dict(**result,temporary_qa=0,approved_beta=len(config["creator_editor"]["allow_account_ids"]),
                editor=config["creator_editor"]["profiles"],transfer=config["creator_portability"]["profiles"])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("check","activate","close","verify","revert"))
    args=parser.parse_args()
    if os.geteuid() or sys.flags.optimize:
        parser.error("Use the existing release operator.")
    os.umask(0o077)
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        print(json.dumps(apply(args.action),indent=2))
