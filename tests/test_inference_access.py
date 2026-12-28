import http.client
import json
import sys
import tempfile
import threading
import unittest
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from commercial.inference import InferenceAccess
from commercial.security import token_hash
from commercial.service import ServiceError
from coresome.inference_profiles import PROFILES, REGISTRY_DIGEST
from coresome import application_bridge, runtime_supervisor
from gateway.inference import InferenceError, InferenceGateway, chat_payload
from tests.test_commercial_platform import CommercialFixture, SSH_KEY

PROFILE_ID = "vllm-qwen3-14b-awq"
PROFILE = PROFILES[PROFILE_ID]


class RuntimeEnvironmentTests(unittest.TestCase):
    def test_inference_uses_bounded_thread_pools_and_only_workspace_caches(self):
        inherited = {
            "OMP_NUM_THREADS": "128", "XDG_CACHE_HOME": "/root/.cache",
            "LD_PRELOAD": "/workspace/injection.so", "CUDA_VISIBLE_DEVICES": "0,1,2,3",
        }
        with tempfile.TemporaryDirectory() as directory:
            runtime = Path(directory)
            (runtime / "inference-token").write_text("qualification-token")
            with patch.object(runtime_supervisor, "RUNTIME", runtime):
                with patch.dict(runtime_supervisor.os.environ, inherited, clear=True):
                    environment = runtime_supervisor._inference_environment()
        for variable in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
            self.assertEqual(environment[variable], "8")
        for variable in ("XDG_CACHE_HOME", "TORCHINDUCTOR_CACHE_DIR", "TMPDIR"):
            self.assertTrue(environment[variable].startswith("/workspace/"))
        self.assertEqual(environment["CUDA_VISIBLE_DEVICES"], "0,1,2,3")
        self.assertEqual(environment["VLLM_API_KEY"], "qualification-token")
        self.assertNotIn("LD_PRELOAD", environment)


class KeyManagementTests(unittest.TestCase):
    def setUp(self):
        fixture = CommercialFixture()
        self.addCleanup(fixture.close)
        self.service = fixture.service
        fixture.config["inference_api"] = {"origin": "https://api.example.test",
                                           "allow_account_ids": [fixture.customer_auth["user"]["id"]],
                                           "managed_profiles": [PROFILE_ID]}
        self.keys = InferenceAccess(self.service)
        self.customer = fixture.customer_auth
        self.other = fixture.other_auth
        offer = fixture.service.public_offers()["offers"][0]["id"]
        key = self.service.add_ssh_key(self.customer, {"name": "test", "public_key": SSH_KEY})
        quote = self.service.pricing_quote(offer, "pytorch-cuda", gpu_count=1, storage_gb=20)
        deployment = self.service.deploy_instance(self.customer, {
            "name": "api-fixture", "offer_id": offer, "template_id": "pytorch-cuda",
            "gpu_count": 1, "storage_gb": 20, "ssh_key_id": key["id"],
            "expected_pricing_version": quote["pricing_version"],
            "expected_policy_version": quote["policy_version"],
            "expected_hourly_usd": quote["totals"]["per_hour_usd"],
        }, idempotency_key=str(uuid.uuid4()))
        self.deployment = deployment["id"]
        self.update("""UPDATE deployments SET status='READY', model_id=?, gpu_count=2, qualification_json=?
                        WHERE id=?""", (PROFILE_ID, json.dumps({
            "managed_inference": True, "template_id": "vllm-cuda",
            "template_version": "phase23-1-candidate", "gpu_model": PROFILE.gpu,
            "signature_required": True, "sbom_required": True, "require_same_numa": True,
            "image_digest": PROFILE.image, "registry_digest": REGISTRY_DIGEST,
            "cache_revisions": {PROFILE.model: PROFILE.revision},
        }), self.deployment))
        self.live = patch.object(self.service, "_live_instance_ready", return_value=True).start()
        self.addCleanup(patch.stopall)

    def update(self, sql, args):
        connection = self.service._connection()
        try:
            with self.service.database.transaction(connection):
                connection.execute(sql, args)
        finally:
            connection.close()

    def create(self):
        self.keys.customer(self.customer, self.deployment, "settings", {"enabled": True})
        return self.keys.customer(self.customer, self.deployment, "create", {"name": "Integration", "expires_in_days": 7})

    def test_temporary_key_expires_on_the_server_and_invalid_units_fail_closed(self):
        self.keys.customer(self.customer, self.deployment, "settings", {"enabled": True})
        for days, minutes in [(0, None), (1, 5), (None, 5), (False, 5), (0, 5.0), (0, 0), (0, 60), (0, "5")]:
            with self.subTest(days=days, minutes=minutes), self.assertRaises(ServiceError) as error:
                self.keys.customer(self.customer, self.deployment, "create", {
                    "name": "Short", "expires_in_days": days, "expires_in_minutes": minutes,
                })
            self.assertEqual(error.exception.status, 400)
        key = self.keys.customer(self.customer, self.deployment, "create", {
            "name": "Short", "expires_in_days": 0, "expires_in_minutes": 5,
        })
        view = self.keys.customer(self.customer, self.deployment, "view", {})
        self.assertEqual(view["short_expiry_minutes"], 5)
        entry, = view["keys"]
        self.assertEqual(entry["expires_at"] - entry["created_at"], 300)
        scope = {"deployment_id": self.deployment, "key_hash": token_hash(key["secret"])}
        with patch.object(self.service, "_now", return_value=entry["expires_at"] - 1):
            self.assertEqual(self.keys.authorize(scope)["status"], 200)
        with patch.object(self.service, "_now", return_value=entry["expires_at"]):
            self.assertEqual(self.keys.authorize(scope)["status"], 401)

    def test_scoped_hash_only_lifecycle_and_revocation(self):
        key = self.create()
        scope = {"deployment_id": self.deployment, "key_hash": token_hash(key["secret"])}
        with self.assertRaises(ServiceError) as error:
            self.keys.customer(self.other, self.deployment, "view", {})
        self.assertEqual(error.exception.status, 404)
        view = self.keys.customer(self.customer, self.deployment, "view", {})
        serialized = json.dumps(view)
        self.assertNotIn(key["secret"], serialized)
        self.assertNotIn(scope["key_hash"], serialized)
        self.assertEqual(self.keys.authorize(scope)["status"], 200)
        self.assertEqual(self.keys.authorize({**scope, "deployment_id": f"dep-{uuid.uuid4()}"})["status"], 401)
        self.update("UPDATE deployments SET status = 'STOPPED' WHERE id = ?", (self.deployment,))
        self.assertEqual(self.keys.authorize(scope)["status"], 409)
        self.update("UPDATE deployments SET status = 'READY' WHERE id = ?", (self.deployment,))
        self.assertEqual(self.keys.authorize(scope)["status"], 200)
        self.keys.customer(self.customer, self.deployment, "settings", {"enabled": False})
        self.assertEqual(self.keys.authorize(scope)["status"], 403)
        self.keys.customer(self.customer, self.deployment, "settings", {"enabled": True})
        self.keys.customer(self.customer, self.deployment, "revoke", {"key_id": key["id"]})
        self.assertEqual(self.keys.authorize(scope)["status"], 401)

    def test_acceptance_allowlist_denies_existing_keys_outside_selected_accounts(self):
        key = self.create()
        scope = {"deployment_id": self.deployment, "key_hash": token_hash(key["secret"])}
        settings = self.service.config["inference_api"]
        for value in (None, [], PROFILE_ID, ["unqualified"]):
            settings["managed_profiles"] = value
            self.assertEqual(self.keys.authorize(scope)["status"], 401)
        settings["managed_profiles"] = [PROFILE_ID]
        settings["enabled"] = False
        self.assertEqual(self.keys.authorize(scope)["status"], 401)
        del settings["enabled"]
        del settings["allow_account_ids"]
        self.assertEqual(self.keys.authorize(scope)["status"], 401)
        self.assertEqual(self.keys.customer(self.customer, self.deployment, "view", {}), {"supported": False})
        settings["allow_account_ids"] = self.customer["user"]["id"]
        self.assertEqual(self.keys.authorize(scope)["status"], 401)
        settings["allow_account_ids"] = [self.other["user"]["id"]]
        self.assertEqual(self.keys.customer(self.customer, self.deployment, "view", {}), {"supported": False})
        with self.assertRaises(ServiceError) as error:
            self.keys.customer(self.customer, self.deployment, "settings", {"enabled": True})
        self.assertEqual(error.exception.status, 404)
        self.assertEqual(self.keys.authorize(scope), {"status": 401})
        settings["allow_account_ids"] = [self.customer["user"]["id"]]
        self.assertEqual(self.keys.authorize(scope)["status"], 200)

    def test_expiry_health_funding_and_usage(self):
        key = self.create()
        scope = {"deployment_id": self.deployment, "key_hash": token_hash(key["secret"])}
        self.live.return_value = False
        self.assertEqual(self.keys.authorize(scope)["status"], 409)
        self.live.return_value = True
        with patch.object(self.service, "_available_funding_balance", return_value=0):
            self.assertEqual(self.keys.authorize(scope)["status"], 402)
        self.keys.record({"deployment_id": self.deployment, "key_id": key["id"], "outcome": "success",
                          "latency_ms": 105, "ttft_ms": 24, "input_tokens": 10, "output_tokens": 5})
        view = self.keys.customer(self.customer, self.deployment, "view", {})
        self.assertEqual((view["requests"], view["successful"], view["input_tokens"], view["output_tokens"]), (1, 1, 10, 5))
        self.assertIsNotNone(view["keys"][0]["last_used_at"])
        self.update("UPDATE inference_keys SET expires_at = 0 WHERE id = ?", (key["id"],))
        self.assertEqual(self.keys.authorize(scope)["status"], 401)
        replacement = self.create()
        self.update("UPDATE deployments SET status = 'TERMINATED' WHERE id = ?", (self.deployment,))
        self.assertEqual(self.keys.authorize({**scope, "key_hash": token_hash(replacement["secret"])})["status"], 401)


class GatewayTransportTests(unittest.TestCase):
    def test_agent_readiness_requires_authenticated_exact_model_discovery(self):
        class ModelResponse:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return None

            def read(self, _limit):
                return json.dumps({"data": [{"id": PROFILE.model}]}).encode()

        with tempfile.TemporaryDirectory() as directory:
            token = Path(directory) / "inference-token"
            token.write_bytes(b"a" * 43)
            metadata = token.with_name("application.json")
            metadata.write_text(json.dumps({"model": PROFILE.model}))
            with patch.object(application_bridge, "INFERENCE_TOKEN_PATH", token), patch.object(
                application_bridge, "HTTPConnection",
            ) as http, patch("builtins.print"):
                connection = http.return_value
                connection.getresponse.return_value = ModelResponse()
                self.assertEqual(application_bridge._inference_ready(), 0)
                connection.request.assert_called_once_with(
                    "GET", "/v1/models", headers={"Authorization": "Bearer " + "a" * 43},
                )
                metadata.write_text(json.dumps({"model": "incorrect-model"}))
                self.assertEqual(application_bridge._inference_ready(), 1)

    def test_payload_validates_model_roles_and_limits(self):
        base = {"model": PROFILE.model, "messages": [{"role": "user", "content": "Hello"}]}
        result, stream, include = chat_payload(json.dumps({**base, "stream": True}).encode(), PROFILE)
        self.assertTrue(stream)
        self.assertFalse(include)
        self.assertEqual(json.loads(result)["stream_options"], {"include_usage": True})
        for overrides in ({"model": "another"}, {"max_tokens": 2048}, {"temperature": 300},
                          {"messages": [{"role": "user", "content": [{"type": "text"}]}]}, {"tools": []}):
            with self.subTest(overrides=overrides), self.assertRaises(InferenceError):
                chat_payload(json.dumps({**base, **overrides}).encode(), PROFILE)

    def test_concurrency_and_stream_limits_are_scoped(self):
        gateway = InferenceGateway(
            {"inference_api": {"enabled": True, "instance_concurrency": 2, "instance_streams": 1}},
            None, None,
        )
        gateway._reserve("deployment-a", "account-a", True)
        with self.assertRaises(InferenceError) as error:
            gateway._reserve("deployment-a", "account-a", True)
        self.assertEqual(error.exception.status, 429)
        gateway._reserve("deployment-a", "account-a", False)
        with self.assertRaises(InferenceError) as error:
            gateway._reserve("deployment-a", "account-a", False)
        self.assertEqual(error.exception.status, 429)
        gateway._reserve("deployment-b", "account-b", True)
        gateway._release("deployment-a", "account-a", True)
        gateway._reserve("deployment-a", "account-a", True)

    def test_gateway_requires_independent_account_and_profile_selection(self):
        complete = dict(enabled=True, allow_account_ids=["account"], managed_profiles=[PROFILE_ID])
        for invalid in ({"enabled": True}, {**complete, "allow_account_ids": "account"},
                        {**complete, "managed_profiles": []}, {**complete, "managed_profiles": ["unknown"]},
                        {**complete, "allow_account_ids": [None]}, {**complete, "enabled": False}):
            self.assertFalse(InferenceGateway({"inference_api": invalid}, None, None).enabled)

    def test_openai_models_and_real_http_stream_through_gateway(self):
        # The subprocess is a deterministic engine transport fixture. This test
        # exercises real HTTP framing and pipes without allocating a GPU.
        deployment = f"dep-{uuid.uuid4()}"
        auth = {"status": 200, "account_id": "account", "infra_id": "infra",
                "key_id": str(uuid.uuid4()), "profile_id": PROFILE_ID}
        stats = []
        program = r"""import json, sys
line = sys.stdin.buffer.readline()
headers = {}
while (header := sys.stdin.buffer.readline()) != b"\r\n":
    name, value = header.decode().strip().split(":", 1)
    headers[name] = value.strip()
body = sys.stdin.buffer.read(int(headers["Content-Length"]))
assert "Authorization" not in headers
if b"/v1/models" in line:
    output = json.dumps({"data": [{"id": %r, "root": "/engine-internal-path"}]}).encode()
    kind = b"application/json"
else:
    assert json.loads(body)["stream_options"]["include_usage"]
    output = (b'data: {"choices":[{"delta":{"content":"hi"}}]}\n\n'
              b'data: {"choices":[],"usage":{"prompt_tokens":4,"completion_tokens":2}}\n\n'
              b'data: [DONE]\n\n')
    kind = b"text/event-stream"
sys.stdout.buffer.write(b"HTTP/1.1 200 OK\r\nContent-Type: " + kind + b"\r\nContent-Length: " +
                        str(len(output)).encode() + b"\r\n\r\n" + output)
""" % PROFILE.model
        commercial = SimpleNamespace(
            inference_authorize=lambda scope: auth if scope["deployment_id"] == deployment else {"status": 401},
            inference_usage=lambda record: stats.append(dict(record)),
        )
        lease = SimpleNamespace(command_argv=lambda: [sys.executable, "-c", program])
        gateway = InferenceGateway({"inference_api": {"enabled": True, "allow_account_ids":["account"],
                                                      "managed_profiles":[PROFILE_ID]}}, commercial,
                                   SimpleNamespace(acquire=lambda *_, **_options: lease))
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def send_json(self, status, value):
                data = json.dumps(value).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                gateway.serve(self)

            def do_POST(self):
                gateway.serve(self)

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            self.addCleanup(server.server_close)
            serving = threading.Thread(target=server.serve_forever)
            serving.start()
            try:
                url = f"/inference/{deployment}/v1"
                headers = {"Authorization": "Bearer cs_inf_" + "a" * 43, "Content-Type": "application/json"}
                with_http = http.client.HTTPConnection(*server.server_address, timeout=5)
                try:
                    for mismatch in ({"account_id":"other"}, {"profile_id":"vllm-qwen3-32b-awq"}):
                        with patch.dict(auth, mismatch):
                            with_http.request("GET", url + "/models", headers=headers)
                            denied = with_http.getresponse()
                            self.assertEqual(denied.status, 401)
                            denied.read()
                            self.assertFalse(stats)
                    with_http.request("GET", url + "/models", headers=headers)
                    models = with_http.getresponse()
                    self.assertEqual(models.status, 200)
                    self.assertNotIn(b"/engine-internal-path", models.read())
                    with_http.request("POST", url + "/chat/completions",
                                      json.dumps({"model": PROFILE.model, "stream": True,
                                                  "messages": [{"role": "user", "content": "Hello"}]}), headers)
                    response = with_http.getresponse()
                    self.assertEqual(response.status, 200)
                    stream = response.read()
                    self.assertIn(b"data: [DONE]", stream)
                    self.assertNotIn(b"prompt_tokens", stream)
                finally:
                    with_http.close()
            finally:
                server.shutdown()
                serving.join()
        self.assertEqual(stats[-1]["outcome"], "success")
        self.assertEqual((stats[-1]["input_tokens"], stats[-1]["output_tokens"]), (4, 2))
        self.assertIsNotNone(stats[-1]["ttft_ms"])
