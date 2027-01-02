"""Verify that the offline evidence check preserves failures as well as successes."""

import unittest
from copy import deepcopy

from scripts.creative.check_review import reconcile, trials


class Review(unittest.TestCase):
    def setUp(self):
        self.expected = trials()
        self.receipts = deepcopy(self.expected)
        for receipt in self.receipts.values():
            images = receipt.setdefault("artifacts", {})
            receipt["renders"] = receipt.pop("outcomes")
            for row in receipt["renders"]:
                if "views" in row:
                    row["refs"] = row.pop("views")
                if row.get("sha256"):
                    images[row["name"] + ".png"] = row.pop("sha256")

    def test_inventory(self):
        self.assertEqual(
            len(reconcile(self.expected, self.receipts)),
            sum(x["completed"] for x in self.expected.values()),
        )

    def test_handback_and_billing_cannot_be_rewritten(self):
        for label, change in (
            ("base4080", {"mining_restored": True}),
            ("collection", {"storage_released": False}),
            ("dual5080", {"count": 1}),
            ("campaign", {"ready_equivalent_usd": 0}),
            ("campaign", {"closed_intervals": 0}),
        ):
            updated = deepcopy(self.receipts)
            updated[label].update(change)
            with (
                self.subTest(label=label, change=change),
                self.assertRaises(AssertionError),
            ):
                reconcile(self.expected, updated)

    def test_missing_failed_request(self):
        rows = self.receipts["qwen-bf16"]["renders"]
        rows[:] = [row for row in rows if row["state"] == "complete"]
        with self.assertRaises(ValueError):
            reconcile(self.expected, self.receipts)

    def test_changed_reference_order_or_output(self):
        for mode in ("refs", "png", "seed"):
            updated = deepcopy(self.receipts)
            run = updated["collection"]
            shot = run["renders"][0]
            if mode == "refs":
                shot["refs"].reverse()
            elif mode == "png":
                run["artifacts"][shot["name"] + ".png"] = "0" * 64
            else:
                shot["seed"] += 1
            with self.subTest(mode=mode), self.assertRaises(AssertionError):
                reconcile(self.expected, updated)
