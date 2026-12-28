#!/usr/bin/env python3
"""Run the repository's copyable client examples against the real HTTP gateway and an engine fixture."""

import argparse
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from gateway.inference import InferenceGateway

ENGINE = r"""
import json, sys

line = sys.stdin.buffer.readline()
headers = {}
while (line := sys.stdin.buffer.readline()) != b"\r\n":
    name, value = line.decode().strip().split(":", 1)
    headers[name] = value.strip()
request = json.loads(sys.stdin.buffer.read(int(headers["Content-Length"])))
reply = "The test gateway served a response."
common = {"id": "chatcmpl-fixture", "created": 1798395100, "model": request["model"]}
usage = {"prompt_tokens": 6, "completion_tokens": 7, "total_tokens": 13}
if request.get("stream"):
    kind = b"text/event-stream"
    common["object"] = "chat.completion.chunk"
    parts = (
        {**common, "choices": [{"index": 0, "delta": {"role":"assistant", "content": reply}, "finish_reason":None}]},
        {**common, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]},
        {**common, "choices": [], "usage": usage},
    )
    body = b"".join(b"data: " + json.dumps(event).encode() + b"\n\n" for event in parts) + b"data: [DONE]\n\n"
else:
    kind = b"application/json"
    body = json.dumps({**common, "object": "chat.completion", "usage": usage,
        "choices": [{"index": 0, "message": {"role": "assistant", "content": reply}, "finish_reason": "stop"}]}).encode()
sys.stdout.buffer.write(b"HTTP/1.1 200 OK\r\nContent-Type: " + kind + b"\r\nContent-Length: " +
                        str(len(body)).encode() + b"\r\n\r\n" + body)
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python-sdk", type=Path, required=True, help="Python executable with the OpenAI SDK installed")
    parser.add_argument("--javascript-sdk", type=Path, required=True, help="Local npm prefix with the OpenAI SDK installed")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    guide = (ROOT / "docs/INSTANCE_INFERENCE_API.md").read_text()
    examples = dict(re.findall(r"^~~~(bash|python|javascript)\n(.*?)^~~~", guide, re.M | re.S))
    deployment_id = f"dep-{uuid.uuid4()}"
    secret = "cs_inf_" + secrets.token_urlsafe(32)
    digest = hashlib.sha256(secret.encode()).hexdigest()
    auth = {"status": 200, "account_id": "fixture-account", "infra_id": "fixture-infra",
            "key_id": str(uuid.uuid4()), "profile_id": "vllm-qwen3-14b-awq"}
    def authorize(scope):
        if scope["deployment_id"] == deployment_id and secrets.compare_digest(scope["key_hash"], digest):
            return auth
        return {"status": 401}

    commercial = SimpleNamespace(inference_authorize=authorize, inference_usage=lambda _result: None)
    lease = SimpleNamespace(command_argv=lambda: [sys.executable, "-c", ENGINE])
    runtime = InferenceGateway({"inference_api": {"enabled": True, "allow_account_ids":[auth["account_id"]],
                                                  "managed_profiles":[auth["profile_id"]]}}, commercial,
                               SimpleNamespace(acquire=lambda *_args, **_kwargs: lease))

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            runtime.serve(self)

        def send_json(self, status, value):
            data = json.dumps(value).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        serving = threading.Thread(target=server.serve_forever)
        serving.start()
        try:
            environment = {**os.environ,
                           "CORESOME_BASE_URL": f"http://127.0.0.1:{server.server_port}/inference/{deployment_id}/v1",
                           "CORESOME_API_KEY": secret}
            with tempfile.TemporaryDirectory(prefix="inference-examples-", dir=args.javascript_sdk) as directory:
                node_script = Path(directory) / "example.mjs"
                node_script.write_text(examples["javascript"])
                checks = {}
                for name, command, source in (
                    ("curl_stream", ["bash", "-s"], examples["bash"]),
                    ("python_openai_stream", [str(args.python_sdk), "-"], examples["python"]),
                    ("javascript_openai_completion", ["node", str(node_script)], None),
                ):
                    result = subprocess.run(command, input=source, env=environment, timeout=15,
                                            capture_output=True, check=True, text=True)
                    if "The test gateway served a response." not in result.stdout:
                        raise RuntimeError(f"The documented client example failed: {name}")
                    if name == "curl_stream" and "[DONE]" not in result.stdout:
                        raise RuntimeError("The curl example did not receive the SSE completion marker.")
                    checks[name] = True
        finally:
            server.shutdown()
            serving.join()
    with args.output.open("x") as destination:
        json.dump({"transport": "real instance HTTP gateway with an isolated upstream fixture", "checks": checks},
                  destination, indent=2)
        destination.write("\n")


if __name__ == "__main__":
    main()
