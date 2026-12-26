"""Rank deployable configurations using configuration-level benchmark evidence."""

import math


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
    if _positive(tokens) and _positive(context):
        return ("decode", precision, context, measured.get("benchmark_protocol")), float(tokens)

    seconds = measured.get("generation_seconds")
    protocol = measured.get("benchmark_protocol")
    settings = tuple(measured.get(field) for field in ("width", "height", "steps"))
    if protocol and _positive(seconds) and all(_positive(value) for value in settings):
        return ("generation", precision, protocol, *settings, measured.get("frames")), 1 / seconds
    return None


def _positive(value):
    return type(value) in (float, int) and math.isfinite(value) and value > 0


def rank_configurations(candidates):
    available = [item for item in candidates if item["available"]]

    def by_price(item):
        return item["hourly_usd"], item["gpu_count"], item["id"]

    if available:
        cheapest = min(available, key=by_price)
        cheapest["lowest_cost"] = True
        recommendation = cheapest
        evidence = [_performance(item) for item in available]
        if (
            len(available) > 1
            and all(evidence)
            and all(entry[0] == evidence[0][0] for entry in evidence)
        ):
            rated = [(item, entry[1]) for item, entry in zip(available, evidence)]
            recommendation = min(
                rated, key=lambda pair: (pair[0]["hourly_usd"] / pair[1], *by_price(pair[0])),
            )[0]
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
