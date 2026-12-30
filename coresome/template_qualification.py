from __future__ import annotations

"""Shared, pure template qualification rules for commercial APIs and hosts."""

import itertools
import re
from dataclasses import dataclass, field
from typing import Any, Iterable


_VERSION_RE = re.compile(r"^(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:[-.+].*)?$")
_SIGNED_REGISTRY_IMAGE_RE = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9._:-]*(?:/[A-Za-z0-9._:-]+)+"
    r"@(sha256:[0-9a-f]{64})$"
)
_LOCAL_IMAGE_ID_RE = re.compile(r"^sha256:[0-9a-f]{64}$")


def version_tuple(value: object) -> tuple[int, int, int] | None:
    """Parse a comparable numeric prefix from a driver/CUDA version."""
    match = _VERSION_RE.fullmatch(str(value or "").strip())
    if not match:
        return None
    return tuple(int(part or 0) for part in match.groups())  # type: ignore[return-value]


def version_in_range(
    value: object, minimum: object, maximum_exclusive: object
) -> bool:
    current = version_tuple(value)
    lower = version_tuple(minimum)
    upper = version_tuple(maximum_exclusive)
    return (
        current is not None
        and lower is not None
        and upper is not None
        and lower <= current < upper
    )


def registry_digest_from_reference(image: object) -> str | None:
    """Return the manifest digest from an immutable registry reference."""
    match = _SIGNED_REGISTRY_IMAGE_RE.fullmatch(str(image or ""))
    return match.group(1) if match else None


@dataclass(frozen=True)
class TemplateQualificationDecision:
    qualified: bool
    code: str
    reason: str
    selected_gpu_uuids: tuple[str, ...] = ()
    qualification_id: str | None = None
    details: dict[str, Any] = field(default_factory=dict)
    checks: tuple[dict[str, Any], ...] = ()

    def contract(self, template: dict[str, Any]) -> dict[str, Any]:
        if not self.qualified:
            raise ValueError("an unqualified template has no deployment contract")
        contract = {
            "qualification_id": self.qualification_id,
            "template_id": template["id"],
            "template_version": template.get("template_version"),
            "cuda_version": template.get("cuda_version"),
            "image": template.get("image"),
            # Docker resolves an immutable registry reference to its local
            # config image ID. Keep the signed manifest digest distinct.
            "registry_digest": self.details.get("registry_digest"),
            "image_digest": self.details.get("image_digest"),
            "signature_required": bool(
                self.details.get("signature_required")
            ),
            "sbom_required": bool(
                self.details.get("sbom_required")
            ),
            "gpu_model": self.details.get("gpu_model"),
            "gpu_models": list(self.details.get("gpu_models") or []),
            "gpu_count": self.details.get("gpu_count"),
            "driver_min": self.details.get("driver_min"),
            "driver_max_exclusive": self.details.get(
                "driver_max_exclusive"
            ),
            "allow_shared_pcie": bool(
                self.details.get("allow_shared_pcie")
            ),
            "allow_shared_iommu": bool(
                self.details.get("allow_shared_iommu")
            ),
            "require_same_numa": bool(
                self.details.get("require_same_numa")
            ),
            "validated_at": self.details.get("validated_at"),
            "updated_at": self.details.get("updated_at"),
        }
        for key in ("min_vcpus", "min_memory_mb", "min_storage_bytes"):
            if key in self.details:
                contract[key] = self.details[key]
        if self.details.get("cache_revisions"):
            contract["cache_revisions"] = self.details["cache_revisions"]
        return contract


def _check(
    checks: list[dict[str, Any]], code: str, passed: bool, message: str
) -> None:
    checks.append(
        {"code": code, "passed": bool(passed), "message": message}
    )


def _gpu_topologies(gpus: Iterable[dict[str, Any]]) -> set[tuple[str, str]]:
    shared: set[tuple[str, str]] = set()
    rows = list(gpus)
    for left, right in itertools.combinations(rows, 2):
        left_topology = left.get("topology") or {}
        right_topology = right.get("topology") or {}
        if (
            left_topology.get("pcie_parent")
            and left_topology.get("pcie_parent")
            == right_topology.get("pcie_parent")
        ):
            shared.add(("shared_pcie", str(left_topology["pcie_parent"])))
        if (
            left_topology.get("pcie_root_port")
            and left_topology.get("pcie_root_port")
            == right_topology.get("pcie_root_port")
        ):
            shared.add(
                ("shared_root_port", str(left_topology["pcie_root_port"]))
            )
        if (
            left_topology.get("iommu_group") is not None
            and left_topology.get("iommu_group")
            == right_topology.get("iommu_group")
        ):
            shared.add(("shared_iommu", str(left_topology["iommu_group"])))
    return shared


def evaluate_template_qualification(
    *,
    template: dict[str, Any],
    rules: Iterable[dict[str, Any]],
    host: dict[str, Any] | None,
    eligible_gpus: Iterable[dict[str, Any]],
    gpu_model: str,
    gpu_count: int,
    capacity: dict[str, Any] | None,
    vcpus: int | None = None,
    memory_mb: int | None = None,
    storage_bytes: int | None = None,
    require_online: bool = True,
) -> TemplateQualificationDecision:
    """Evaluate one exact template offer using persisted, measured evidence.

    This function is intentionally pure. The commercial catalog, quote,
    configuration, deployment transaction and tests all call it so the same
    exact-host/model/count/topology rule cannot drift between screens and APIs.
    """
    checks: list[dict[str, Any]] = []
    if not template.get("active"):
        _check(checks, "template_active", False, "Template is disabled")
        return TemplateQualificationDecision(
            False,
            "TEMPLATE_DISABLED",
            "This template is currently disabled by an administrator.",
            checks=tuple(checks),
        )
    if template.get("qualification") != "internal-qualified":
        _check(
            checks,
            "template_state",
            False,
            "Template has not passed image qualification",
        )
        return TemplateQualificationDecision(
            False,
            "TEMPLATE_UNAVAILABLE",
            "This template has not passed image and runtime qualification.",
            checks=tuple(checks),
        )
    if host is None:
        return TemplateQualificationDecision(
            False,
            "OFFER_UNAVAILABLE",
            "The selected physical host is unavailable.",
            checks=(
                {
                    "code": "host_online",
                    "passed": False,
                    "message": "Physical host is unavailable",
                },
            ),
        )
    if require_online:
        online = host.get("status") == "ONLINE"
        _check(
            checks,
            "host_online",
            online,
            "Physical host is online"
            if online
            else "Physical host is offline or unavailable",
        )
        if not online:
            return TemplateQualificationDecision(
                False,
                "HOST_OFFLINE",
                "The selected physical host is offline.",
                checks=tuple(checks),
            )

    mixed_scope = str(gpu_model) == "__MIXED__"
    all_eligible = [dict(gpu) for gpu in eligible_gpus]
    matching = [
        dict(rule)
        for rule in rules
        if rule.get("active")
        and str(rule.get("qualification_state") or "")
        in {"internal-qualified", "production-qualified"}
        and str(rule.get("host_id")) == str(host.get("host_id"))
        and (
            str(rule.get("gpu_model")) == str(gpu_model)
            or (
                mixed_scope
                and str(rule.get("gpu_model")) == "__MIXED__"
            )
        )
        and int(rule.get("min_gpu_count") or 0)
        <= gpu_count
        <= int(rule.get("max_gpu_count") or 0)
    ]
    if not matching:
        _check(
            checks,
            "exact_scope",
            False,
            "No measured qualification exists for this host, GPU family, and count",
        )
        return TemplateQualificationDecision(
            False,
            "TEMPLATE_NOT_QUALIFIED_ON_OFFER",
            (
                "This template has not been qualified on this exact host, "
                "GPU family, and GPU count."
            ),
            checks=tuple(checks),
        )

    models: dict[str, list[dict[str, Any]]] = {}
    for gpu in eligible_gpus:
        models.setdefault(str(gpu.get("model")), []).append(dict(gpu))

    failures: list[tuple[str, str, dict[str, Any]]] = []
    for rule in matching:
        model = str(rule["gpu_model"])
        model_gpus = all_eligible if mixed_scope else models.get(model, [])
        rule_checks = list(checks)
        _check(
            rule_checks,
            "gpu_count_scope",
            len(model_gpus) >= gpu_count,
            (
                f"{len(model_gpus)} eligible "
                f"{'mixed qualified' if mixed_scope else model} GPUs; "
                f"{gpu_count} required"
            ),
        )
        if len(model_gpus) < gpu_count:
            failures.append(
                (
                    "OFFER_CHANGED",
                    "The selected offer no longer has enough eligible GPUs.",
                    {"rule": rule, "checks": rule_checks},
                )
            )
            continue

        version_match = str(rule.get("template_version") or "") == str(
            template.get("template_version") or ""
        ) and str(rule.get("cuda_version") or "") == str(
            template.get("cuda_version") or ""
        )
        _check(
            rule_checks,
            "template_version",
            version_match,
            (
                "Template, CUDA, and qualification versions match"
                if version_match
                else "Template or CUDA version changed after qualification"
            ),
        )
        if not version_match:
            failures.append(
                (
                    "TEMPLATE_VERSION_MISMATCH",
                    "The template changed after its qualification evidence was recorded.",
                    {"rule": rule, "checks": rule_checks},
                )
            )
            continue

        expected_digest = rule.get("image_digest")
        actual_digest = template.get("image_digest")
        signature_required = bool(rule.get("signature_required"))
        if signature_required:
            # Docker's containerd image store reports the manifest/index
            # digest as .Id, while classic overlay2 reports the config digest.
            # Both are exact local identities for the same registry manifest,
            # so the expected .Id is recorded per host in the rule.
            image_match = bool(
                _LOCAL_IMAGE_ID_RE.fullmatch(str(expected_digest or ""))
            )
        else:
            image_match = (
                str(expected_digest) == str(actual_digest)
                if expected_digest
                else True
            )
        _check(
            rule_checks,
            "image_identity",
            image_match,
            (
                "Host-local image identity is recorded for the signed registry manifest"
                if image_match and signature_required
                else (
                    "Immutable image identity matches the qualification"
                    if image_match and expected_digest
                    else (
                        "Internal qualification uses the pinned local image ID"
                        if image_match
                        else "Image digest differs from the qualified image"
                    )
                )
            ),
        )
        if not image_match:
            failures.append(
                (
                    "IMAGE_VERSION_MISMATCH",
                    "The image changed after qualification and must be retested.",
                    {"rule": rule, "checks": rule_checks},
                )
            )
            continue

        registry_digest = registry_digest_from_reference(template.get("image"))
        expected_registry_digest = rule.get("registry_digest")
        recorded_registry_digest = template.get("registry_digest")
        supply_chain_match = True
        if signature_required:
            supply_chain_match = bool(
                registry_digest
                and expected_registry_digest
                and recorded_registry_digest
                and str(expected_registry_digest) == registry_digest
                and str(recorded_registry_digest) == registry_digest
                and _LOCAL_IMAGE_ID_RE.fullmatch(str(expected_digest or ""))
                and bool(rule.get("sbom_required"))
            )
        _check(
            rule_checks,
            "signed_image_identity",
            supply_chain_match,
            (
                "Signed registry manifest and local image ID match the qualification"
                if supply_chain_match
                else (
                    "Legacy internal qualification does not enforce a registry manifest"
                    if not signature_required
                    else "Signed registry digest, local image ID, or SBOM contract does not match"
                )
            ),
        )
        if not supply_chain_match:
            failures.append(
                (
                    "IMAGE_IDENTITY_MISMATCH",
                    "The signed image identity changed after qualification and must be retested.",
                    {"rule": rule, "checks": rule_checks},
                )
            )
            continue

        selected_uuids: tuple[str, ...] | None = None
        selected_topologies: set[tuple[str, str]] = set()
        selected_numa_node: int | None = None
        numa_blocked = False
        for candidate in itertools.combinations(model_gpus, gpu_count):
            shared = _gpu_topologies(candidate)
            shared_pcie = any(
                kind in {"shared_pcie", "shared_root_port"}
                for kind, _ in shared
            )
            shared_iommu = any(kind == "shared_iommu" for kind, _ in shared)
            if shared_pcie and not bool(rule.get("allow_shared_pcie")):
                continue
            if shared_iommu and not bool(rule.get("allow_shared_iommu")):
                continue
            if bool(rule.get("require_same_numa")):
                nodes = [
                    (gpu.get("topology") or {}).get("numa_node")
                    for gpu in candidate
                ]
                if (
                    any(
                        isinstance(node, bool)
                        or not isinstance(node, int)
                        or node < 0
                        for node in nodes
                    )
                    or len(set(nodes)) != 1
                ):
                    numa_blocked = True
                    continue
                selected_numa_node = int(nodes[0])
            selected_uuids = tuple(
                sorted(str(gpu["uuid"]) for gpu in candidate)
            )
            selected_topologies = shared
            break
        topology_match = selected_uuids is not None
        topology_failure_message = (
            "The selected GPU count requires every GPU to be on one NUMA node"
            if numa_blocked and bool(rule.get("require_same_numa"))
            else "No qualified same-host GPU topology is available"
        )
        _check(
            rule_checks,
            "gpu_topology",
            topology_match,
            (
                "Selected GPU topology is qualified for this workload"
                if topology_match
                else topology_failure_message
            ),
        )
        if not topology_match:
            failures.append(
                (
                    "GPU_TOPOLOGY_UNQUALIFIED",
                    topology_failure_message,
                    {"rule": rule, "checks": rule_checks},
                )
            )
            continue

        assert selected_uuids is not None
        selected_map = {str(gpu["uuid"]): gpu for gpu in model_gpus}
        selected = [selected_map[item] for item in selected_uuids]
        drivers_ok = bool(selected) and all(
            version_in_range(
                gpu.get("driver_version"),
                rule.get("driver_min"),
                rule.get("driver_max_exclusive"),
            )
            for gpu in selected
        )
        _check(
            rule_checks,
            "driver_version",
            drivers_ok,
            (
                "Host NVIDIA driver is inside the qualified range"
                if drivers_ok
                else "Host NVIDIA driver is outside the qualified range"
            ),
        )
        if not drivers_ok:
            failures.append(
                (
                    "DRIVER_UNQUALIFIED",
                    (
                        "The host NVIDIA driver is outside the qualified range "
                        f"{rule['driver_min']} to below "
                        f"{rule['driver_max_exclusive']}."
                    ),
                    {"rule": rule, "checks": rule_checks},
                )
            )
            continue

        min_vcpus = int(rule["min_vcpus"])
        min_memory_mb = int(rule["min_memory_mb"])
        min_storage_bytes = int(rule["min_storage_bytes"])
        package_ok = all(
            requested is None or requested >= minimum
            for requested, minimum in (
                (vcpus, min_vcpus),
                (memory_mb, min_memory_mb),
                (storage_bytes, min_storage_bytes),
            )
        )
        resource_ok = package_ok
        if capacity is not None:
            available = set(
                capacity.get("available_rentable_gpu_uuids") or []
            )
            resource_ok = resource_ok and all(
                uuid in available for uuid in selected_uuids
            )
        _check(
            rule_checks,
            "host_resources",
            resource_ok,
            (
                "CPU, RAM, storage, and current host capacity satisfy the package"
                if resource_ok
                else "Current host CPU, RAM, or storage cannot satisfy the package"
            ),
        )
        if not resource_ok:
            failures.append(
                (
                    "RESOURCE_UNAVAILABLE",
                    (
                        "The host cannot guarantee the selected CPU, RAM, and storage package right now."
                        if package_ok else (
                            f"This environment requires at least {min_vcpus} vCPU, "
                            f"{min_memory_mb / 1024:g} GiB system RAM and "
                            f"{min_storage_bytes / 1024**3:g} GiB SSD. Choose another tested GPU configuration."
                        )
                    ),
                    {"rule": rule, "checks": rule_checks},
                )
            )
            continue

        details = {
            "qualification_id": rule["id"],
            "min_vcpus": min_vcpus,
            "min_memory_mb": min_memory_mb,
            "min_storage_bytes": min_storage_bytes,
            "qualification_state": rule["qualification_state"],
            "host_id": host["host_id"],
            "gpu_model": model,
            "gpu_models": sorted(
                {str(gpu.get("model") or "") for gpu in selected}
            ),
            "gpu_count": gpu_count,
            "driver_min": rule["driver_min"],
            "driver_max_exclusive": rule["driver_max_exclusive"],
            "cuda_version": rule["cuda_version"],
            "template_version": rule["template_version"],
            "image_digest": expected_digest,
            "registry_digest": (
                registry_digest
                if signature_required
                else expected_registry_digest
            ),
            "signature_required": bool(
                rule.get("signature_required")
            ),
            "sbom_required": bool(rule.get("sbom_required")),
            "allow_shared_pcie": bool(rule.get("allow_shared_pcie")),
            "allow_shared_iommu": bool(rule.get("allow_shared_iommu")),
            "require_same_numa": bool(rule.get("require_same_numa")),
            "selected_numa_node": selected_numa_node,
            "validated_at": rule.get("validated_at"),
            "updated_at": rule.get("updated_at"),
            "evidence": rule.get("evidence") or {},
            "cache_revisions": rule.get("cache_revisions"),
            "shared_topology": [
                {"kind": kind, "value": value}
                for kind, value in sorted(selected_topologies)
            ],
        }
        return TemplateQualificationDecision(
            True,
            "QUALIFIED",
            "Template is compatible with this exact host, GPU family, and count.",
            selected_gpu_uuids=selected_uuids,
            qualification_id=str(rule["id"]),
            details=details,
            checks=tuple(rule_checks),
        )

    first = failures[0] if failures else (
        "TEMPLATE_NOT_QUALIFIED_ON_OFFER",
        "This template has not been qualified for the selected configuration.",
        {"checks": checks},
    )
    return TemplateQualificationDecision(
        False,
        first[0],
        first[1],
        checks=tuple(first[2].get("checks") or checks),
        details={"rule": first[2].get("rule")} if first[2].get("rule") else {},
    )
