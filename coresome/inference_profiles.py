"""Exact signed inference profiles eligible for managed transport."""

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

RESOURCE_PATH = re.compile(r"/inference/(dep-[0-9a-f-]{36})/v1(/.*)?", re.ASCII)
API_KEY = re.compile(r"cs_inf_[A-Za-z0-9_-]{43}", re.ASCII)
REGISTRY_DIGEST = "sha256:6d878308d7c1b72c59c5be6119d12f2ea4cbb8a5b2aac74d9adf5aebaa24fbfd"


@dataclass(frozen=True)
class InferenceProfile:
    model: str
    revision: str
    image: str
    gpu: str
    context: int
    gpu_count: int = 2
    template_version: str = "phase23-1-candidate"
    template_id: str = "vllm-cuda"
    require_same_numa: bool = True

    @property
    def output_limit(self) -> int:
        return min(1024, self.context // 2)


PROFILES = {
    "vllm-qwen3-14b-awq": InferenceProfile(
        "qwen3-14b-awq", "31c69efc29464b6bb0aee1398b5a7b50a99340c3",
        "sha256:7c03a7f899b1c13d23e60fcd0d3a9631156c9c969da661b96f83e61292632a56",
        "NVIDIA GeForce RTX 5080", 2048,
    ),
    "vllm-qwen3-32b-awq": InferenceProfile(
        "qwen3-32b-awq", "0499c3ac83fdef8810b907a23894ba91e95eddd8",
        REGISTRY_DIGEST, "NVIDIA GeForce RTX 4080 SUPER", 4096,
    ),
    "vllm-deepseek-r1-distill-qwen-7b": InferenceProfile(
        "deepseek-r1-distill-qwen-7b", "916b56a44061fd5cd7d6a8fb632557ed4f724f60",
        REGISTRY_DIGEST, "NVIDIA GeForce RTX 4090", 2048,
        gpu_count=1, template_version="phase23-2-managed-candidate", require_same_numa=False,
    ),
    "vllm-qwen2.5-72b-instruct-awq": InferenceProfile(
        "qwen2.5-72b-instruct-awq", "698703eae6604af048a3d2f509995dc302088217",
        REGISTRY_DIGEST, "NVIDIA GeForce RTX 4090", 4096,
        gpu_count=4, template_version="phase23-2-managed-candidate", template_id="vllm-multigpu-cuda",
        require_same_numa=False,
    ),
}


def matched_profile(model_id, contract, gpu_count):
    profile = PROFILES.get(model_id)
    if (
        profile is not None
        and gpu_count == profile.gpu_count
        and contract.get("template_id") == profile.template_id
        and contract.get("template_version") == profile.template_version
        and contract.get("signature_required") is True
        and contract.get("sbom_required") is True
        and contract.get("require_same_numa") is profile.require_same_numa
        and contract.get("registry_digest") == REGISTRY_DIGEST
        and contract.get("image_digest") == profile.image
        and contract.get("gpu_model") == profile.gpu
        and contract.get("cache_revisions") == {profile.model: profile.revision}
    ):
        return profile
    return None


def inference_origin(config):
    settings = config.get("inference_api")
    value = settings.get("origin") if isinstance(settings, dict) else None
    if not isinstance(value, str) or any(c.isspace() for c in value) or "\\" in value:
        return ""
    try:
        parsed = urlsplit(value)
        _ = parsed.port
    except ValueError:
        return ""
    if (parsed.scheme == "https" and parsed.hostname and not parsed.username
            and not parsed.password and parsed.path in {"", "/"}
            and not parsed.query and not parsed.fragment):
        return f"https://{parsed.netloc}"
    return ""


def inference_enabled_for(config, account_id, model_id):
    """Restrict a production acceptance rollout to explicitly named accounts."""
    settings = config.get("inference_api", {})
    if not isinstance(settings, dict) or not inference_origin(config):
        return False
    accounts = settings.get("allow_account_ids")
    profiles = settings.get("managed_profiles")
    return bool(settings.get("enabled", True) is True
                and isinstance(account_id, str) and account_id and isinstance(accounts, list)
                and account_id in accounts and isinstance(profiles, list)
                and isinstance(model_id, str) and model_id in PROFILES and model_id in profiles)
