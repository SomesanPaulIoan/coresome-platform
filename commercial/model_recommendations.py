"""Rank deployable configurations using configuration-level benchmark evidence."""

import math
from collections import defaultdict


def _performance(configuration):
    """Return a comparison key and throughput for a measured configuration."""
    if not configuration.get("configuration_id"):
        return None
    measured = configuration.get("configuration_benchmark") or {}
    precision = configuration.get("precision")
    if not precision:
        return None
    tokens = measured.get("tokens_per_second")
    context = measured.get("tested_context_tokens")
    protocol = measured.get("benchmark_protocol")
    if protocol and _positive(tokens) and _positive(context):
        return ("decode", precision, protocol, context), float(tokens)

    training = measured.get("training_tokens_per_second")
    if protocol and _positive(training):
        return ("training", precision, protocol), float(training)

    seconds = measured.get("generation_seconds")
    settings = tuple(measured.get(field) for field in ("width", "height", "steps"))
    if protocol and _positive(seconds) and all(_positive(value) for value in settings):
        return ("generation", precision, protocol, *settings, measured.get("frames"), measured.get("fps")), 1 / seconds
    return None


def _positive(value):
    return type(value) in (float, int) and math.isfinite(value) and value > 0


def rank_configurations(candidates):
    available = [item for item in candidates if item["available"]]
    comparison_groups = defaultdict(list)
    for item in candidates:
        item["best_value"] = False
        performance = _performance(item)
        if performance:
            workload, rate = performance
            item["performance_comparison"] = {"workload": list(workload), "rate": rate}
            if item["available"]:
                comparison_groups[workload].append((item, rate))

    def by_price(item):
        return item["hourly_usd"], item["gpu_count"], item["id"]

    if available:
        cheapest = min(available, key=by_price)
        cheapest["lowest_cost"] = True
        recommendation = cheapest
        comparable = [group for group in comparison_groups.values() if len(group) > 1]
        if len(comparable) == 1:
            rated = comparable[0]
            best_value = min(
                rated, key=lambda pair: (pair[0]["hourly_usd"] / pair[1], *by_price(pair[0])),
            )[0]
            best_value["best_value"] = True
            if len(rated) == len(available):
                recommendation = best_value
            fastest, speed = min(rated, key=lambda pair: (-pair[1], *by_price(pair[0])))
            if any(value < speed for _, value in rated):
                fastest["higher_performance"] = True
        recommendation["recommended"] = True

    candidates.sort(key=lambda item: (
        not item["available"], not item["recommended"], not item["lowest_cost"],
        not item["higher_performance"], *by_price(item),
    ))
    for item in candidates:
        item.pop("configuration_benchmark", None)
