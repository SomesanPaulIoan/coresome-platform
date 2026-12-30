from __future__ import annotations

import hashlib
import json
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from coresome.included_resources import SYSTEM_RAM_POLICY_KEY, nominal_vram_gib


PRICING_ENGINE_VERSION = 5
INCLUDED_RESOURCES_ENGINE_VERSION = 6
HOURS_PER_DAY = Decimal("24")
DAYS_PER_MONTH = Decimal("30")
HOURS_PER_MONTH = HOURS_PER_DAY * DAYS_PER_MONTH
MINUTES_PER_HOUR = Decimal("60")
USD_QUANTUM = Decimal("0.00000001")
GIB = Decimal("1024")


def _decimal(value: Any) -> Decimal:
    return Decimal(str(value))


def _usd(value: Decimal) -> float:
    return float(value.quantize(USD_QUANTUM, rounding=ROUND_HALF_UP))


def snapshot_from_pricing_row(
    row: Any,
    policy_row: Any,
    *,
    now: float,
    nominal_vram_mb: int,
):
    included_effective = dict(policy_row).get("included_resources_effective_at")
    gpu_hour = _decimal(row["gpu_hour_usd"])
    additional_storage_month = _decimal(
        policy_row["additional_storage_gib_month_usd"]
    )
    nominal_vram = nominal_vram_gib(nominal_vram_mb)
    vcpus_per_gpu = int(policy_row["vcpus_per_gpu"])
    ram_gib_per_gpu = int(
        (_decimal(nominal_vram) * _decimal(policy_row["ram_ratio_to_nominal_vram"]))
        .quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    )
    ram_gib_per_gpu = int(dict(policy_row).get("fixed_ram_gib_per_gpu", ram_gib_per_gpu))
    included_storage = int(policy_row["included_storage_gib_per_gpu"])
    snapshot = {
        "engine_version": PRICING_ENGINE_VERSION,
        "pricing_version": int(row["pricing_version"]),
        "policy_version": int(policy_row["policy_version"]),
        "model": str(row["model"]),
        "currency": "USD",
        "snapshot_at": now,
        "units": {
            "gpu": "GPU-hour",
            "vcpu": "vCPU",
            "memory": "GiB",
            "storage": "GiB",
            "additional_storage": "GiB-month",
            "hours_per_day": 24,
            "days_per_month": 30,
            "hours_per_month": 720,
        },
        "rates": {
            "gpu_hour_usd": _usd(gpu_hour),
            "additional_storage_gib_month_usd": _usd(
                additional_storage_month
            ),
        },
        "standard_package": {
            "vcpus_per_gpu": vcpus_per_gpu,
            "nominal_vram_gib_per_gpu": nominal_vram,
            "ram_ratio_to_nominal_vram": float(
                policy_row["ram_ratio_to_nominal_vram"]
            ),
            "ram_gib_per_gpu": ram_gib_per_gpu,
            "included_storage_gib_per_gpu": included_storage,
        },
        "minimum_package": {
            "vcpus_per_gpu": int(
                policy_row["min_vcpus_per_gpu"]
                if "min_vcpus_per_gpu" in policy_row.keys()
                else 2
            ),
            "memory_gib_per_gpu": int(
                policy_row["min_memory_gib_per_gpu"]
                if "min_memory_gib_per_gpu" in policy_row.keys()
                else 8
            ),
        },
        "max_gpus_per_allocation": int(
            policy_row["max_gpus_per_allocation"]
            if "max_gpus_per_allocation" in policy_row.keys()
            else 64
        ),
        "policy": {
            "provisioning_charged": False,
            "gpu_rental_includes_standard_package": True,
            "cpu_ram_included_in_gpu_price": True,
            "included_storage_in_gpu_price": True,
            "additional_storage_billed_while_reserved": True,
            "gpu_rental_charged_while_stopped": False,
            "full_storage_billed_while_stopped": True,
            "cpu_ram_included_within_standard_package": True,
            "adaptive_resource_package_supported": True,
            "stopped_policy": (
                "Stopping releases GPU, CPU, RAM and compute ports while "
                "retaining the encrypted local SSD on its original host. "
                "GPU rental stops; the entire reserved SSD is billed at the "
                "configured storage rate until the instance starts or is "
                "permanently terminated."
            ),
        },
    }

    if included_effective:
        snapshot["engine_version"] = INCLUDED_RESOURCES_ENGINE_VERSION
        snapshot["policy"].update({
            "included_resources_effective_at": included_effective,
            "additional_storage_billed_while_reserved": False,
            "full_storage_billed_while_stopped": False,
            "adaptive_resource_package_supported": False,
            "stopped_policy": (
                "Stop releases compute. Your encrypted workspace stays on its "
                "original host at no ongoing charge, subject to the retention policy."
            ),
        })
    if dict(policy_row).get("adaptive_cpu_effective_at"):
        snapshot["policy"]["adaptive_cpu_effective_at"] = policy_row["adaptive_cpu_effective_at"]
    if dict(policy_row).get("cpu_policy_version") == 2:
        snapshot["policy"].update(cpu_policy_version=2, adaptive_resource_package_supported=True)
    if dict(policy_row).get(SYSTEM_RAM_POLICY_KEY):
        snapshot["policy"][SYSTEM_RAM_POLICY_KEY] = policy_row[SYSTEM_RAM_POLICY_KEY]
    return snapshot


def normalize_snapshot(raw: dict[str, Any]) -> dict[str, Any]:
    """Interpret v3 snapshots and preserve grandfathered v1 rental terms."""
    if int(raw.get("engine_version") or 1) >= 3:
        cleaned = dict(raw)
        cleaned.pop("test_pricing", None)
        cleaned.pop("pricing_test_data", None)
        return cleaned
    gpu_hour = _decimal(raw.get("gpu_hour_usd", 0))
    vcpu_hour = _decimal(raw.get("vcpu_hour_usd", 0))
    memory_hour = _decimal(
        raw.get("memory_gib_hour_usd", raw.get("memory_gb_hour_usd", 0))
    )
    storage_hour = _decimal(raw.get("storage_gb_hour_usd", 0))
    return {
        "engine_version": 1,
        "pricing_version": 0,
        "policy_version": 0,
        "model": str(raw.get("model") or ""),
        "currency": "USD",
        "snapshot_at": raw.get("snapshot_at"),
        "legacy_snapshot": True,
        "units": {
            "gpu": "GPU-hour",
            "vcpu": "vCPU-hour",
            "memory": "GiB-hour",
            "storage": "GiB-hour",
            "hours_per_day": 24,
            "days_per_month": 30,
            "hours_per_month": 720,
        },
        "rates": {
            "gpu_hour_usd": _usd(gpu_hour),
            "vcpu_hour_usd": _usd(vcpu_hour),
            "memory_gib_hour_usd": _usd(memory_hour),
            "storage_gib_hour_usd": _usd(storage_hour),
        },
        "standard_package": {},
        "policy": {
            "provisioning_charged": False,
            "gpu_rental_includes_standard_package": False,
            "cpu_ram_included_in_gpu_price": False,
            "included_storage_in_gpu_price": False,
            "additional_storage_billed_while_reserved": False,
            "gpu_rental_charged_while_stopped": False,
            "full_storage_billed_while_stopped": False,
            "stopped_policy": (
                "Legacy rental terms: stopped reservations do not accrue "
                "charges; start resumes the original hourly rates."
            ),
        },
    }


def public_rate_card(row: Any, policy_row: Any) -> dict[str, Any]:
    snapshot = snapshot_from_pricing_row(
        row,
        policy_row,
        now=0.0,
        nominal_vram_mb=0,
    )
    package = snapshot["standard_package"]
    return {
        "model": snapshot["model"],
        "pricing_version": snapshot["pricing_version"],
        "policy_version": snapshot["policy_version"],
        "pricing_engine_version": snapshot["engine_version"],
        "gpu_hour_usd": snapshot["rates"]["gpu_hour_usd"],
        "additional_storage_gib_month_usd": snapshot["rates"][
            "additional_storage_gib_month_usd"
        ],
        "additional_storage_rates": storage_rate_breakdown(
            snapshot["rates"]["additional_storage_gib_month_usd"]
        ),
        "standard_package": {
            "vcpus_per_gpu": package["vcpus_per_gpu"],
            "ram_ratio_to_nominal_vram": package[
                "ram_ratio_to_nominal_vram"
            ],
            "included_storage_gib_per_gpu": package[
                "included_storage_gib_per_gpu"
            ],
        },
        "minimum_package": snapshot.get("minimum_package") or {},
        "max_gpus_per_allocation": snapshot.get(
            "max_gpus_per_allocation", 64
        ),
        "currency": "USD",
        "units": snapshot["units"],
        "policy": snapshot["policy"],
    }


def storage_rate_breakdown(month_usd: Any) -> dict[str, float | int]:
    """Return one authoritative prorated view of the additional SSD rate."""
    month = _decimal(month_usd)
    return {
        "per_gib_month_usd": _usd(month),
        "per_gib_30d_usd": _usd(month),
        "per_gib_720h_usd": _usd(month),
        "per_gib_24h_usd": _usd(month / DAYS_PER_MONTH),
        "per_gib_hour_usd": _usd(month / HOURS_PER_MONTH),
        "per_gib_minute_usd": _usd(
            month / (HOURS_PER_MONTH * MINUTES_PER_HOUR)
        ),
        "hours_per_month": int(HOURS_PER_MONTH),
        "days_per_month": int(DAYS_PER_MONTH),
    }


def _component(
    *,
    component_id: str,
    label: str,
    quantity: Decimal | int,
    quantity_unit: str,
    rate: Decimal,
    rate_unit: str,
    cost_per_hour: Decimal,
    included: bool,
) -> dict[str, Any]:
    return {
        "id": component_id,
        "label": label,
        "quantity": float(_decimal(quantity)),
        "quantity_unit": quantity_unit,
        "unit_rate_usd": _usd(rate),
        "rate_unit": rate_unit,
        "included": included,
        "cost_per_minute_usd": _usd(cost_per_hour / MINUTES_PER_HOUR),
        "cost_per_hour_usd": _usd(cost_per_hour),
        "cost_per_24h_usd": _usd(cost_per_hour * HOURS_PER_DAY),
        "cost_per_30d_usd": _usd(cost_per_hour * HOURS_PER_MONTH),
        "stopped_cost_per_hour_usd": _usd(cost_per_hour),
    }


def standard_resources(
    raw_snapshot: dict[str, Any],
    *,
    gpu_count: int,
    total_storage_gib: int,
    vcpus: int | None = None,
    memory_mb: int | None = None,
) -> dict[str, int]:
    snapshot = normalize_snapshot(raw_snapshot)
    package = snapshot.get("standard_package") or {}
    if not package:
        raise ValueError("snapshot has no standard package policy")
    included_storage = (
        gpu_count * int(package["included_storage_gib_per_gpu"])
    )
    fixed = snapshot["engine_version"] >= INCLUDED_RESOURCES_ENGINE_VERSION
    if fixed:
        included_storage = total_storage_gib
    if total_storage_gib < included_storage:
        raise ValueError(
            f"storage must include at least {included_storage} GiB"
        )
    standard_vcpus = gpu_count * int(package["vcpus_per_gpu"])
    standard_memory_mb = int(snapshot.get("fixed_memory_mb") or (
        gpu_count * int(package["ram_gib_per_gpu"]) * 1024
    ))
    minimum = snapshot.get("minimum_package") or {
        "vcpus_per_gpu": int(package["vcpus_per_gpu"]),
        "memory_gib_per_gpu": int(package["ram_gib_per_gpu"]),
    }
    min_vcpus = gpu_count * int(minimum["vcpus_per_gpu"])
    min_memory_mb = gpu_count * int(minimum["memory_gib_per_gpu"]) * 1024
    dynamic = snapshot["policy"].get("cpu_policy_version") == 2
    if fixed:
        if not dynamic:
            min_vcpus = standard_vcpus
        min_memory_mb = standard_memory_mb
    effective_vcpus = standard_vcpus if vcpus is None else int(vcpus)
    effective_memory_mb = (
        standard_memory_mb if memory_mb is None else int(memory_mb)
    )
    # Dynamic bounds are rechecked with the current host and selected GPUs
    # at quote, acceptance and reservation. This is the runtime's hard limit.
    maximum_vcpus = 256 if dynamic else standard_vcpus
    if not (min_vcpus <= effective_vcpus <= maximum_vcpus):
        raise ValueError(
            f"vCPU allocation must be between {min_vcpus} and {maximum_vcpus}"
        )
    if not (min_memory_mb <= effective_memory_mb <= standard_memory_mb):
        raise ValueError(
            "memory allocation must be between "
            f"{min_memory_mb} and {standard_memory_mb} MiB"
        )
    return {
        "vcpus": effective_vcpus,
        "memory_mb": effective_memory_mb,
        "standard_vcpus": standard_vcpus,
        "standard_memory_mb": standard_memory_mb,
        "minimum_vcpus": min_vcpus,
        "minimum_memory_mb": min_memory_mb,
        "included_storage_gib": included_storage,
        "additional_storage_gib": total_storage_gib - included_storage,
        "total_storage_gib": total_storage_gib,
    }


def legacy_quote_snapshot(
    raw_snapshot: dict[str, Any],
    *,
    gpu_count: int,
    vcpus: int,
    memory_mb: int,
    storage_gb: int,
) -> dict[str, Any]:
    snapshot = normalize_snapshot(raw_snapshot)
    rates = snapshot["rates"]
    gpu_hour = _decimal(rates["gpu_hour_usd"]) * gpu_count
    memory_gib = _decimal(memory_mb) / GIB
    components = [
        _component(
            component_id="gpu",
            label="GPU rental",
            quantity=gpu_count,
            quantity_unit="GPU",
            rate=_decimal(rates["gpu_hour_usd"]),
            rate_unit="GPU-hour",
            cost_per_hour=gpu_hour,
            included=False,
        ),
        _component(
            component_id="cpu",
            label="CPU",
            quantity=vcpus,
            quantity_unit="vCPU",
            rate=_decimal(rates["vcpu_hour_usd"]),
            rate_unit="vCPU-hour",
            cost_per_hour=_decimal(rates["vcpu_hour_usd"]) * vcpus,
            included=False,
        ),
        _component(
            component_id="memory",
            label="System RAM",
            quantity=memory_gib,
            quantity_unit="GiB",
            rate=_decimal(rates["memory_gib_hour_usd"]),
            rate_unit="GiB-hour",
            cost_per_hour=_decimal(rates["memory_gib_hour_usd"]) * memory_gib,
            included=False,
        ),
        _component(
            component_id="storage",
            label="Local SSD",
            quantity=storage_gb,
            quantity_unit="GiB",
            rate=_decimal(rates["storage_gib_hour_usd"]),
            rate_unit="GiB-hour",
            cost_per_hour=_decimal(rates["storage_gib_hour_usd"]) * storage_gb,
            included=False,
        ),
    ]
    total_hour = sum(
        (_decimal(item["cost_per_hour_usd"]) for item in components),
        Decimal("0"),
    )
    return {
        "quote_id": "legacy" + hashlib.sha256(
            json.dumps(raw_snapshot, sort_keys=True).encode("utf-8")
        ).hexdigest()[:26],
        "engine_version": 1,
        "pricing_version": 0,
        "policy_version": 0,
        "model": snapshot["model"],
        "currency": "USD",
        "legacy_snapshot": True,
        "configuration": {
            "gpu_count": gpu_count,
            "vcpus": vcpus,
            "memory_mb": memory_mb,
            "memory_gib": float(memory_gib),
            "storage_gib": storage_gb,
            "included_storage_gib": 0,
            "additional_storage_gib": storage_gb,
        },
        "components": components,
        "totals": {
            "per_minute_usd": _usd(total_hour / MINUTES_PER_HOUR),
            "per_hour_usd": _usd(total_hour),
            "per_24h_usd": _usd(total_hour * HOURS_PER_DAY),
            "per_30d_usd": _usd(total_hour * HOURS_PER_MONTH),
        },
        "stopped_totals": {
            "per_minute_usd": 0.0,
            "per_hour_usd": 0.0,
            "per_24h_usd": 0.0,
            "per_30d_usd": 0.0,
        },
        "units": snapshot["units"],
        "standard_package": {},
        "policy": snapshot["policy"],
        "rates": rates,
    }


def quote_snapshot(
    raw_snapshot: dict[str, Any],
    *,
    gpu_count: int,
    storage_gb: int,
    vcpus: int | None = None,
    memory_mb: int | None = None,
    gpu_hour_override_usd: float | None = None,
) -> dict[str, Any]:
    snapshot = normalize_snapshot(raw_snapshot)
    if int(snapshot["engine_version"]) < 3:
        # Legacy snapshots are never quoted to new customers. This branch only
        # protects callers displaying a grandfathered deployment.
        raise ValueError("new quotes require a standard-package snapshot")
    resources = standard_resources(
        snapshot,
        gpu_count=gpu_count,
        total_storage_gib=storage_gb,
        vcpus=vcpus,
        memory_mb=memory_mb,
    )
    rates = snapshot["rates"]
    gpu_rate = _decimal(rates["gpu_hour_usd"])
    storage_month = _decimal(
        rates["additional_storage_gib_month_usd"]
    )
    gpu_hour = (
        _decimal(gpu_hour_override_usd)
        if gpu_hour_override_usd is not None
        else gpu_rate * gpu_count
    )
    additional_storage_hour = (
        storage_month
        * resources["additional_storage_gib"]
        / HOURS_PER_MONTH
    )
    total_hour = gpu_hour + additional_storage_hour
    included_storage_hour = (
        storage_month
        * resources["included_storage_gib"]
        / HOURS_PER_MONTH
    )

    components = [
        _component(
            component_id="gpu",
            label="GPU rental",
            quantity=gpu_count,
            quantity_unit="GPU",
            rate=gpu_rate,
            rate_unit="GPU-hour",
            cost_per_hour=gpu_hour,
            included=False,
        ),
        _component(
            component_id="cpu",
            label="CPU",
            quantity=resources["vcpus"],
            quantity_unit="vCPU",
            rate=Decimal("0"),
            rate_unit="included",
            cost_per_hour=Decimal("0"),
            included=True,
        ),
        _component(
            component_id="memory",
            label="System RAM",
            quantity=resources["memory_mb"] // 1024,
            quantity_unit="GiB",
            rate=Decimal("0"),
            rate_unit="included",
            cost_per_hour=Decimal("0"),
            included=True,
        ),
        _component(
            component_id="included_storage",
            label="Included SSD",
            quantity=resources["included_storage_gib"],
            quantity_unit="GiB",
            rate=Decimal("0"),
            rate_unit="included",
            cost_per_hour=Decimal("0"),
            included=True,
        ),
        _component(
            component_id="additional_storage",
            label="Additional SSD",
            quantity=resources["additional_storage_gib"],
            quantity_unit="GiB",
            rate=storage_month,
            rate_unit="GiB-month",
            cost_per_hour=additional_storage_hour,
            included=storage_month == 0,
        ),
    ]
    stopped_gpu_charged = bool(
        snapshot.get("policy", {}).get("gpu_rental_charged_while_stopped", True)
    )
    if stopped_gpu_charged:
        stopped_hour = total_hour
        stopped_totals = {
            "per_minute_usd": _usd(stopped_hour / MINUTES_PER_HOUR),
            "per_hour_usd": _usd(stopped_hour),
            "per_24h_usd": _usd(stopped_hour * HOURS_PER_DAY),
            "per_30d_usd": _usd(stopped_hour * HOURS_PER_MONTH),
        }
    else:
        components[0]["stopped_cost_per_hour_usd"] = 0.0
        components[3]["stopped_cost_per_hour_usd"] = _usd(
            included_storage_hour
        )
        components[4]["stopped_cost_per_hour_usd"] = _usd(
            additional_storage_hour
        )
        stopped_hour = (
            storage_month * resources["total_storage_gib"] / HOURS_PER_MONTH
        )
        stopped_totals = {
            "per_minute_usd": _usd(stopped_hour / MINUTES_PER_HOUR),
            "per_hour_usd": _usd(stopped_hour),
            "per_24h_usd": _usd(stopped_hour * HOURS_PER_DAY),
            "per_30d_usd": _usd(stopped_hour * HOURS_PER_MONTH),
        }
    if snapshot["engine_version"] >= INCLUDED_RESOURCES_ENGINE_VERSION:
        components = [component for component in components if component["id"] != "additional_storage"]
    canonical = json.dumps(
        {
            "engine_version": snapshot["engine_version"],
            "pricing_version": snapshot["pricing_version"],
            "policy_version": snapshot["policy_version"],
            "rates": rates,
            "standard_package": snapshot["standard_package"],
            "gpu_count": gpu_count,
            "storage_gb": storage_gb,
            "vcpus": resources["vcpus"],
            "memory_mb": resources["memory_mb"],
            "gpu_hour_total_usd": str(gpu_hour),
            **({"cpu_policy_version": 2} if snapshot["policy"].get("cpu_policy_version") == 2 else {}),
            **(
                {SYSTEM_RAM_POLICY_KEY: snapshot["policy"][SYSTEM_RAM_POLICY_KEY]}
                if snapshot["policy"].get(SYSTEM_RAM_POLICY_KEY) else {}
            ),
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return {
        "quote_id": hashlib.sha256(canonical).hexdigest()[:32],
        "engine_version": snapshot["engine_version"],
        "pricing_version": snapshot["pricing_version"],
        "policy_version": snapshot["policy_version"],
        "model": snapshot["model"],
        "currency": "USD",
        "legacy_snapshot": False,
        "configuration": {
            "gpu_count": gpu_count,
            "vcpus": resources["vcpus"],
            "memory_mb": resources["memory_mb"],
            "memory_gib": resources["memory_mb"] // 1024,
            "storage_gib": storage_gb,
            "standard_vcpus": resources["standard_vcpus"],
            "standard_memory_mb": resources["standard_memory_mb"],
            "minimum_vcpus": resources["minimum_vcpus"],
            "minimum_memory_mb": resources["minimum_memory_mb"],
            "adaptive_package": (
                resources["vcpus"] != resources["standard_vcpus"]
                or resources["memory_mb"] != resources["standard_memory_mb"]
            ),
            "included_storage_gib": resources["included_storage_gib"],
            "additional_storage_gib": resources[
                "additional_storage_gib"
            ],
        },
        "components": components,
        "totals": {
            "per_minute_usd": _usd(total_hour / MINUTES_PER_HOUR),
            "per_hour_usd": _usd(total_hour),
            "per_24h_usd": _usd(total_hour * HOURS_PER_DAY),
            "per_30d_usd": _usd(total_hour * HOURS_PER_MONTH),
        },
        "stopped_totals": stopped_totals,
        "units": snapshot["units"],
        "standard_package": snapshot["standard_package"],
        "policy": snapshot["policy"],
        "rates": rates,
    }


def interval_cost(
    raw_snapshot: dict[str, Any],
    *,
    charge_kind: str,
    seconds: float,
    gpu_seconds: float,
    gpu_count: int,
    vcpus: int,
    memory_mb: int,
    storage_gb: int,
    additional_storage_gib: int | None = None,
) -> float:
    snapshot = normalize_snapshot(raw_snapshot)
    rates = snapshot["rates"]
    seconds_d = max(Decimal("0"), _decimal(seconds))
    gpu_seconds_d = max(Decimal("0"), _decimal(gpu_seconds))
    hours = seconds_d / Decimal("3600")
    if snapshot["engine_version"] < 3:
        if charge_kind != "COMPUTE_RUNNING":
            return 0.0
        cost = (
            gpu_seconds_d * _decimal(rates["gpu_hour_usd"]) / Decimal("3600")
            + hours * vcpus * _decimal(rates["vcpu_hour_usd"])
            + hours
            * (_decimal(memory_mb) / GIB)
            * _decimal(rates["memory_gib_hour_usd"])
            + hours
            * storage_gb
            * _decimal(rates["storage_gib_hour_usd"])
        )
        return _usd(cost)
    if snapshot["engine_version"] >= INCLUDED_RESOURCES_ENGINE_VERSION and charge_kind != "COMPUTE_RUNNING":
        return 0.0
    if additional_storage_gib is None:
        package = snapshot["standard_package"]
        additional_storage_gib = max(
            0,
            storage_gb
            - gpu_count * int(package["included_storage_gib_per_gpu"]),
        )
    if charge_kind == "COMPUTE_RUNNING":
        mixed_total = snapshot.get("mixed_rate_total_gpu_hour_usd")
        if mixed_total is not None and gpu_count > 0:
            cost = (
                gpu_seconds_d
                / _decimal(gpu_count)
                * _decimal(mixed_total)
                / Decimal("3600")
            )
        else:
            cost = (
                gpu_seconds_d
                * _decimal(rates["gpu_hour_usd"])
                / Decimal("3600")
            )
    elif charge_kind == "STOPPED_RESERVATION":
        cost = (
            hours
            * gpu_count
            * _decimal(rates["gpu_hour_usd"])
        )
    elif charge_kind == "STOPPED_STORAGE":
        cost = (
            seconds_d
            * storage_gb
            * _decimal(rates["additional_storage_gib_month_usd"])
            / (HOURS_PER_MONTH * Decimal("3600"))
        )
    elif charge_kind == "STORAGE":
        cost = (
            seconds_d
            * additional_storage_gib
            * _decimal(rates["additional_storage_gib_month_usd"])
            / (HOURS_PER_MONTH * Decimal("3600"))
        )
    else:
        raise ValueError(f"unsupported charge kind: {charge_kind}")
    return _usd(cost)
