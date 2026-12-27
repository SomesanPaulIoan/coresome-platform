import unittest

from commercial.model_recommendations import rank_configurations
from commercial.server import public_pricing_payload


def configuration(key, count, price, speed, *, available=True, context=3855):
    return {
        "id": key, "configuration_id": key, "gpu_count": count,
        "hourly_usd": price, "available": available, "precision": "AWQ",
        "configuration_benchmark": {
            "tokens_per_second": speed, "tested_context_tokens": context, "benchmark_protocol": "fixed-chat-decode",
        },
        "recommended": False, "lowest_cost": False, "higher_performance": False,
    }


class ModelRecommendationTests(unittest.TestCase):
    def test_comparable_results_can_prefer_fewer_gpus(self):
        four = configuration("four", 4, 1.4, 58)
        five = configuration("five", 5, 1.75, 35)
        reserved = configuration("reserved", 3, 1.05, 100, available=False)
        candidates = [five, reserved, four]
        rank_configurations(candidates)
        self.assertEqual(candidates, [four, five, reserved])
        for label in ("recommended", "lowest_cost", "higher_performance", "best_value"):
            self.assertTrue(four[label])
            self.assertFalse(reserved[label])
        self.assertNotIn("configuration_benchmark", four)

    def test_noncomparable_results_leave_performance_unranked(self):
        short = configuration("short-context", 4, 1.4, 58, context=2048)
        long = configuration("long-context", 5, 1.75, 120)
        rank_configurations([short, long])
        self.assertTrue(short["recommended"])
        self.assertFalse(any(item["higher_performance"] for item in (short, long)))

    def test_no_live_recommendations_when_capacity_is_unavailable(self):
        unavailable = configuration("reserved", 4, 1.4, 58, available=False)
        rank_configurations([unavailable])
        self.assertFalse(any(unavailable[label] for label in (
            "recommended", "lowest_cost", "higher_performance",
        )))

    def test_best_measured_value_can_differ_from_lowest_hourly_price(self):
        cheap = configuration("cheap", 2, 0.54, 18)
        fast = configuration("fast", 1, 0.70, 30)
        unmeasured = configuration("unmeasured", 1, 0.35, None)
        rank_configurations([cheap, fast, unmeasured])
        self.assertTrue(unmeasured["lowest_cost"] and unmeasured["recommended"])
        self.assertTrue(fast["best_value"] and fast["higher_performance"])
        self.assertFalse(unmeasured["best_value"])

    def test_public_pricing_preserves_quote_and_removes_device_identifiers(self):
        pricing = {"selected_gpu_uuids": ["device-id"],
                   "gpu_breakdown": [{"gpu_uuid": "device-id", "model": "RTX 4090", "gpu_hour_usd": 0.35}]}
        source = {**pricing, "quote": {**pricing, "quote_signature": "signature"}}
        payload = public_pricing_payload(source)
        self.assertNotIn("selected_gpu_uuids", payload)
        self.assertNotIn("selected_gpu_uuids", payload["quote"])
        self.assertEqual(payload["quote"]["quote_signature"], "signature")
        self.assertEqual(payload["gpu_breakdown"], [{"model": "RTX 4090", "gpu_hour_usd": 0.35}])
        self.assertEqual(source["quote"]["gpu_breakdown"][0]["gpu_uuid"], "device-id")
