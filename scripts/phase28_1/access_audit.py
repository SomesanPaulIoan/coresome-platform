"""Read-only commercial verification after the restricted Image Studio promotion."""
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from commercial.config import load_config
from scripts.phase25_3.studio_audit import ReadOnlyCatalog
from scripts.phase28_1.release import (CONFIG, IMAGE_PRIMARY, IMAGE_RELEASE, cohort, owner, qa_policy,
    check_pages, protected, healthy, EDGE, site, BACK, FRONT, digest)


def check():
    config=load_config(CONFIG)
    raw=json.loads(CONFIG.read_bytes())
    policy=raw["image_studio"]
    beta=cohort(raw)
    founder=owner()
    qa=qa_policy()["allow_account_ids"]
    assert policy["release"]==IMAGE_RELEASE and not policy.get("temporary") and not policy.get("previous")
    assert set(policy["allow_account_ids"])==set(founder+beta) and policy["signed_projects"]
    web=site.docs.CURRENT.resolve(strict=True)
    gateway=(EDGE.GATEWAY/"current").resolve(strict=True)
    for file in BACK+FRONT:
        assert digest((web if file in BACK else gateway)/file)==digest(ROOT/file)
    catalog=ReadOnlyCatalog(config)
    overview=catalog._overview()
    offers=catalog._build_offers(overview)
    expected=None
    for uid in founder+beta+qa+[None]:
        data=catalog._public_models(overview,offers,model_id=IMAGE_PRIMARY,studio_user=uid)
        rows=[r for m in data["models"] for r in m["configurations"] if r.get("image_workspace")]
        if uid not in founder+beta:
            assert not rows
            continue
        result={r["configuration_id"]:dict(gpu=r["gpu_model"],models=r["image_workspace"]["models"],
                available=r["available"],hourly_usd=r["hourly_usd"],ram_gib=r["included_memory_gib"],vcpus=r["included_vcpus"],ssd=r["included_storage_gib"]) for r in rows}
        assert len(result)==len(policy["qualified"])==5
        if expected is None:
            expected=result
        assert result==expected
    check_pages()
    return dict(release=web.name,gateway=gateway.name,owner_mfa_enrolled=True,approved_owners=len(founder),
                active_beta_accounts=len(beta),temporary_accounts=0,denied_qa=len(qa),anonymous_denied=True,
                approved_placements=expected,services=len(healthy()),protected_count=len(protected()[0][0]),
                digests_match=True,public_checks=True)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Enable validation")
    print(json.dumps(check(),indent=2))
