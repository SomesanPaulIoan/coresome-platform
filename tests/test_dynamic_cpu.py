import unittest

from commercial.service import ServiceError
from coresome.included_resources import GIB, cpu_range
from tests.test_commercial_platform import CommercialFixture


class DynamicAllocationTests(unittest.TestCase):
    def test_examples_fairness_and_exhaustion(self):
        for free, candidates, target in [(17,4,4),(24,4,6),(32,4,8),(40,5,8),(48,6,8),(60,5,12)]:
            minimum, balanced, maximum = cpu_range(free, candidates, 1)
            self.assertEqual(balanced, target)
            self.assertEqual(maximum, free - minimum*(candidates-1))
        self.assertEqual(cpu_range(17, 4, 2), (4,8,13))
        self.assertEqual(cpu_range(17, 4, 1, 8), (8,8,11))
        self.assertEqual(cpu_range(7, 4, 4), (8,0,0))
        self.assertEqual(cpu_range(7, 4, 3), (6,6,7))
        self.assertEqual(cpu_range(1, 1, 1), (2,0,0))
        for free in range(1, 100):
            for candidates in range(1, 15):
                for count in range(1, candidates+1):
                    low, default, high = cpu_range(free, candidates, count)
                    if low <= high:
                        self.assertLessEqual(low,default)
                        self.assertLessEqual(default,high)
                        self.assertLessEqual(high + 2*(min(candidates,free//2)-count),free)

    def setup_dynamic(self):
        fixture = CommercialFixture()
        self.addCleanup(fixture.close)
        service = fixture.service
        timestamp = "2026-01-01T00:00:00+00:00"
        policy = dict(included_resources_effective_at=timestamp, adaptive_cpu_effective_at=timestamp)
        service.config.update(policy)
        service._quote_signing_key = b"fixture-signing-material-only"*2
        data = fixture.infra.overview_data
        storage = data["hosts"][0]["storage"]
        eligible = [g["uuid"] for g in data["gpus"] if service._offer_gpu_available(g)]
        storage.update(policy, included_vcpus_per_gpu=4, included_workspace_gib_per_gpu=100,
                       included_eligible_gpu_uuids=eligible, included_allocatable_bytes=100*len(eligible)*GIB,
                       cpu_policy_version=2, free_vcpus=4*len(eligible), free_memory_mb=100*1024)
        offer = next(o for o in service.public_offers()["offers"] if o["deployable"])
        return fixture, storage, offer["id"]

    def test_template_minimum_and_exact_signed_allocation(self):
        fixture, storage, offer = self.setup_dynamic()
        service = fixture.service
        def quote(cpu=None, template="ubuntu-cuda"):
            return service.pricing_quote(offer, template, gpu_count=1, storage_gb=0, vcpus=cpu)
        with service.database.transaction(connection := service._connection()):
            connection.execute("UPDATE template_qualifications SET min_vcpus=8 WHERE template_id='pytorch-cuda'")
        connection.close()
        default = quote()
        self.assertEqual(default["configuration"]["vcpus"],4)
        larger = quote(6)
        self.assertEqual(default["totals"], larger["totals"])
        self.assertNotEqual(default["quote_signature"], larger["quote_signature"])
        with self.assertRaises(ServiceError):
            quote(larger["resource_limits"]["maximum_vcpus_total"]+1)
        self.assertEqual(quote(template="pytorch-cuda")["configuration"]["vcpus"],8)
        storage["free_vcpus"] -= 1
        with self.assertRaises(ServiceError):
            quote(template="pytorch-cuda")
        self.assertTrue(quote(4)["quote_signature"])
        storage["free_vcpus"] += 1
        payload = dict(name="cpu-test", offer_id=offer, template_id="ubuntu-cuda", gpu_count=1,
                       expected_storage_gb=100, expected_quote_id=larger["quote_id"],
                       expected_pricing_version=larger["pricing_version"],
                       expected_policy_version=larger["policy_version"],
                       expected_hourly_usd=larger["totals"]["per_hour_usd"],
                       expected_quote_signature=larger["quote_signature"],
                       quote_signature_expires_at=larger["signature_expires_at"])
        with self.assertRaises(ServiceError):
            service.deploy_instance(fixture.customer_auth, dict(payload,vcpus=4), idempotency_key="cpu-tamper")
        deployed=service.deploy_instance(fixture.customer_auth, dict(payload,vcpus=6,expected_vcpus=6),
                                         idempotency_key="cpu-valid")
        self.assertEqual(deployed["resources"]["vcpus"],6)

    def test_exact_restrictions_and_available_fallback(self):
        fixture, storage, offer = self.setup_dynamic()
        service = fixture.service
        storage.update(workspace_filesystem_total_bytes=0, included_workspace_gib_per_gpu=0)
        def selected():
            return next(o for o in service.public_offers()["offers"] if o["id"]==offer)
        self.assertIn("refreshing", selected()["capacity_note"])
        storage.update(workspace_filesystem_total_bytes=1000*GIB, included_workspace_gib_per_gpu=100)
        storage["free_vcpus"]=5
        storage["included_vcpus_per_gpu"]=2
        self.assertEqual(selected()["max_gpu_count"],2)
        self.assertIn("5 vCPUs",selected()["capacity_note"])
        storage["free_vcpus"]=0
        storage["included_eligible_gpu_uuids"]=[]
        storage["cpu_pressure"]={"state":"pressure"}
        self.assertIn("sustained resource pressure",selected()["capacity_note"])
