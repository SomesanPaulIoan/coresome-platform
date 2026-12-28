"""Bounded OpenAI chat transport for explicitly qualified deployments."""

from __future__ import annotations

import hashlib
import json
import re
import select
import subprocess
import threading
import time
from collections import Counter, OrderedDict
from http.client import HTTPException, HTTPResponse
from urllib.parse import urlsplit

from coresome.inference_profiles import API_KEY, PROFILES, RESOURCE_PATH
from .clients import ServiceClientError
from .ssh import SshTransportError, ssh_environment

MAX_BODY = 64 * 1024
MAX_REPLY = 2 * 1024 * 1024
MAX_EVENT = 128 * 1024

ERRORS = {
    400: ("invalid_request_error", "The model rejected the request. Check its parameters and context limit."),
    401: ("invalid_api_key", "Use an active API key issued for this instance."),
    402: ("insufficient_credit", "This account has no spendable rental credit."),
    403: ("api_disabled", "API access has been disabled for this instance or account."),
    404: ("unsupported_endpoint", "Use GET /v1/models or POST /v1/chat/completions."),
    409: ("instance_unavailable", "Wait for the instance to be READY and try again."),
    413: ("request_too_large", "The request exceeds the API body limit."),
    429: ("rate_limit_exceeded", "This API is at its request or concurrency limit. Try again later."),
    502: ("invalid_runtime_response", "The model runtime returned an invalid response."),
    503: ("model_unavailable", "The model is loading or temporarily unavailable. Check the instance and retry."),
    504: ("inference_timeout", "The inference request exceeded its time limit."),
}


class InferenceError(RuntimeError):
    def __init__(self, status, message=None):
        code, default = ERRORS[status]
        super().__init__(message or default)
        self.status = status
        self.payload = {"error": {"message": str(self), "type": code, "code": code, "param": None}}


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field")
        result[key] = value
    return result


def _json_bytes(value):
    return json.dumps(value, separators=(",", ":"), allow_nan=False).encode()


def chat_payload(data, profile):
    invalid = InferenceError(400, "Use a text chat payload with the instance model and supported parameters.")
    try:
        submitted = json.loads(data, object_pairs_hook=_unique_pairs)
        allowed = {"model", "messages", "stream", "stream_options", "max_tokens", "max_completion_tokens",
                   "temperature", "top_p", "seed"}
        if not isinstance(submitted, dict) or set(submitted) - allowed or submitted.get("model") != profile.model:
            raise invalid
        messages = submitted.get("messages")
        if not isinstance(messages, list) or not 1 <= len(messages) <= 64:
            raise invalid
        for message in messages:
            if (not isinstance(message, dict) or set(message) != {"role", "content"}
                    or message["role"] not in ("system", "user", "assistant")
                    or not isinstance(message["content"], str) or not message["content"].strip()):
                raise invalid
        if messages[-1]["role"] != "user":
            raise InferenceError(400, "The last message must use the user role.")
        stream = submitted.get("stream", False)
        options = submitted.pop("stream_options", {})
        include_usage = options.get("include_usage", False) if isinstance(options, dict) else None
        if (type(stream) is not bool or not isinstance(options, dict) or set(options) - {"include_usage"}
                or type(include_usage) is not bool or (options and not stream)):
            raise invalid
        if "max_tokens" in submitted and "max_completion_tokens" in submitted:
            raise invalid
        limit = submitted.pop("max_completion_tokens", submitted.get("max_tokens", 128))
        if type(limit) is not int or not 1 <= limit <= profile.output_limit:
            raise InferenceError(400, f"Set the output limit between 1 and {profile.output_limit} tokens.")
        submitted["max_tokens"] = limit
        for field, low, high in (("temperature", 0, 2), ("top_p", 0, 1)):
            if field in submitted:
                value = submitted[field]
                if type(value) not in (float, int) or not low <= value <= high or (field == "top_p" and value == 0):
                    raise invalid
        if "seed" in submitted and (type(submitted["seed"]) is not int or not 0 <= submitted["seed"] < 2**31):
            raise invalid
        if stream:
            submitted["stream_options"] = {"include_usage": True}
        return _json_bytes(submitted), stream, include_usage
    except (ValueError, RecursionError, UnicodeError) as error:
        raise invalid from error


def _usage(event):
    usage = event.get("usage")
    if not isinstance(usage, dict):
        return None, None
    values = (usage.get("prompt_tokens"), usage.get("completion_tokens"))
    if all(type(count) is int and 0 <= count <= 32768 for count in values):
        return values
    return None, None


def _generated_content(event):
    for choice in event.get("choices") or ():
        delta = choice.get("delta") or {}
        if any(isinstance(delta.get(name), str) and delta[name]
               for name in ("content", "reasoning", "reasoning_content")):
            return True
    return False


class InferenceGateway:
    def __init__(self, config, commercial, leases):
        settings = config.get("inference_api", {})
        accounts = settings.get("allow_account_ids")
        profiles = settings.get("managed_profiles")
        self.accounts = frozenset(a for a in accounts if isinstance(a, str) and a) if isinstance(accounts, list) else frozenset()
        self.profiles = frozenset(name for name in PROFILES if name in profiles) if isinstance(profiles, list) else frozenset()
        self.enabled = bool(settings.get("enabled") is True and self.accounts and self.profiles)
        self.commercial = commercial
        self.leases = leases
        self.slots = threading.BoundedSemaphore(min(8, max(1, int(settings.get("global_concurrency", 4)))))
        self.instance_limit = min(4, max(1, int(settings.get("instance_concurrency", 2))))
        self.stream_limit = min(self.instance_limit, max(1, int(settings.get("instance_streams", 2))))
        self.rpm = min(120, max(1, int(settings.get("instance_rpm", 30))))
        self.duration = min(300, max(15, int(settings.get("request_seconds", 120))))
        self.idle = min(90, max(5, int(settings.get("idle_seconds", 45))))
        self._lock = threading.Lock()
        self._lease_locks = [threading.Lock() for _ in range(16)]
        self._requests = Counter()
        self._streams = Counter()
        self._rates = OrderedDict()

    def _rate_allowed(self, scope, limit):
        minute = int(time.monotonic() // 60)
        key = (minute, scope)
        while self._rates and next(iter(self._rates))[0] < minute:
            self._rates.popitem(last=False)
        if key not in self._rates and len(self._rates) >= 1024:
            return False
        count = self._rates.get(key, 0)
        if count >= limit:
            return False
        self._rates[key] = count + 1
        return True

    def _reserve(self, instance, account, stream):
        with self._lock:
            if (self._requests[instance] >= self.instance_limit
                    or self._requests[account] >= min(4, self.instance_limit * 2)
                    or (stream and self._streams[instance] >= self.stream_limit)
                    or not self._rate_allowed(("instance", instance), self.rpm)
                    or not self._rate_allowed(("account", account), self.rpm * 2)):
                raise InferenceError(429)
            self._requests.update([instance, account])
            if stream:
                self._streams.update([instance])

    def _release(self, instance, account, stream):
        with self._lock:
            for counter, key in [(self._requests, instance), (self._requests, account), (self._streams, instance)]:
                if counter is self._streams and not stream:
                    continue
                counter[key] -= 1
                if counter[key] == 0:
                    del counter[key]

    @staticmethod
    def _request_body(handler, post):
        headers = handler.headers
        lengths = headers.get_all("Content-Length", [])
        if (headers.get_all("Transfer-Encoding") or headers.get_all("Content-Encoding")
                or headers.get_all("Upgrade") or headers.get_all("Expect")
                or len(lengths) > 1 or (lengths and not re.fullmatch(r"[0-9]{1,8}", lengths[0]))):
            raise InferenceError(400, "Use uncompressed JSON with a single Content-Length header.")
        length = int(lengths[0]) if lengths else 0
        if not post:
            if length:
                raise InferenceError(400, "Model discovery does not accept a request body.")
            return b""
        if not length or headers.get_content_type() != "application/json":
            raise InferenceError(400, "Send a JSON request with a Content-Length header.")
        if length > MAX_BODY:
            raise InferenceError(413)
        # Absolute body deadline, independent of how often the client sends bytes.
        deadline = time.monotonic() + 8
        data = bytearray()
        while len(data) < length:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise InferenceError(504)
            handler.connection.settimeout(remaining)
            block = handler.rfile.read1(length - len(data))
            if not block:
                raise InferenceError(400, "The request body ended early.")
            data.extend(block)
        return bytes(data)

    def serve(self, handler):
        handler.close_connection = True
        if not self.enabled:
            self._error(handler, InferenceError(404))
            return
        if not self.slots.acquire(blocking=False):
            self._error(handler, InferenceError(429))
            return
        try:
            self._serve(handler)
        except InferenceError as error:
            self._error(handler, error)
        except TimeoutError:
            self._error(handler, InferenceError(504))
        except (BrokenPipeError, ConnectionResetError):
            pass
        except (OSError, ServiceClientError, SshTransportError):
            self._error(handler, InferenceError(503))
        finally:
            self.slots.release()

    @staticmethod
    def _error(handler, error):
        try:
            handler.send_json(error.status, error.payload)
        except OSError:
            pass

    def _serve(self, handler):
        parsed = urlsplit(handler.path)
        match = RESOURCE_PATH.fullmatch(parsed.path)
        if not match or parsed.query or parsed.fragment or parsed.netloc:
            raise InferenceError(404)
        instance, suffix = match.groups()
        route = {"GET": "/models", "POST": "/chat/completions"}.get(handler.command)
        if not route or suffix != route:
            raise InferenceError(404)
        auth_header = handler.headers.get_all("Authorization", [])
        with self._lock:
            if not self._rate_allowed("preauth", 240):
                raise InferenceError(429)
        if len(auth_header) != 1 or not auth_header[0].startswith("Bearer "):
            raise InferenceError(401)
        secret = auth_header[0][7:]
        if not API_KEY.fullmatch(secret):
            raise InferenceError(401)
        scope = {"deployment_id": instance, "key_hash": hashlib.sha256(secret.encode()).hexdigest()}
        authorization = self.commercial.inference_authorize(scope)
        status = authorization.get("status")
        if status != 200:
            raise InferenceError(status if status in {401, 402, 403, 409} else 503)
        if (authorization.get("account_id") not in self.accounts
                or authorization.get("profile_id") not in self.profiles):
            raise InferenceError(401)
        profile = PROFILES[authorization["profile_id"]]
        payload = self._request_body(handler, handler.command == "POST")
        stream = include_usage = False
        if payload:
            payload, stream, include_usage = chat_payload(payload, profile)
        self._reserve(instance, authorization["account_id"], stream)
        started = time.monotonic()
        usage = {"deployment_id": instance, "key_id": authorization["key_id"], "outcome": "unavailable"}
        try:
            handler.connection.settimeout(5)
            self._proxy(handler, scope, authorization, route, payload, stream, include_usage, profile, usage, started)
        except InferenceError as error:
            usage["outcome"] = {400: "rejected", 429: "rejected", 504: "timeout"}.get(error.status, "unavailable")
            raise
        except (BrokenPipeError, ConnectionResetError):
            usage["outcome"] = "canceled"
            raise
        finally:
            usage["latency_ms"] = int(1000 * (time.monotonic() - started))
            try:
                self.commercial.inference_usage(usage)
            except (OSError, ServiceClientError):
                # Failure to save informational metrics must not retry inference.
                pass
            finally:
                self._release(instance, authorization["account_id"], stream)

    def _proxy(self, handler, scope, authorization, route, payload, stream, include_usage, profile, usage, started):
        instance = scope["deployment_id"]
        lease_id = f"inference:{instance}:{authorization['infra_id']}:{authorization.get('ready_at')}"
        lease_lock = self._lease_locks[hash(instance) % len(self._lease_locks)]
        with lease_lock:
            lease = self.leases.acquire(lease_id, authorization["infra_id"], "application", ttl_s=360)
        if self.commercial.inference_authorize(scope) != authorization:
            raise InferenceError(409)
        # There is no client header, credential, destination or query in this request.
        wire = (
            f"{handler.command} /v1{route} HTTP/1.1\r\nHost: 127.0.0.1:8899\r\nConnection: close\r\n"
            f"Content-Type: application/json\r\nContent-Length: {len(payload)}\r\n\r\n"
        ).encode() + payload
        process = subprocess.Popen(
            lease.command_argv(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, env=ssh_environment(),
        )
        finished = threading.Event()
        last_progress = time.monotonic()
        failure = None
        started_stream = False
        received_headers = False

        def watch():
            nonlocal failure
            poll = select.poll()
            disconnect = select.POLLERR | select.POLLHUP | select.POLLRDHUP
            poll.register(handler.connection, disconnect)
            recheck = time.monotonic() + 2
            while not finished.wait(0.25):
                now = time.monotonic()
                if poll.poll(0):
                    failure = "canceled"
                elif now - started >= self.duration or now - last_progress >= self.idle:
                    failure = "timeout"
                elif now >= recheck:
                    try:
                        if self.commercial.inference_authorize(scope) != authorization:
                            failure = "unavailable"
                    except (OSError, ServiceClientError):
                        failure = "unavailable"
                    recheck = time.monotonic() + 2
                if failure:
                    process.kill()
                    break

        def check_failure():
            if failure == "canceled":
                raise ConnectionResetError()
            if failure:
                raise InferenceError(504 if failure == "timeout" else 503)

        class PipeSocket:
            def makefile(self, _mode):
                return process.stdout

        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
        try:
            assert process.stdin is not None
            process.stdin.write(wire)
            process.stdin.flush()
            with HTTPResponse(PipeSocket()) as upstream:
                upstream.begin()
                received_headers = True
                check_failure()
                if upstream.status != 200:
                    raise InferenceError({400: 400, 422: 400, 429: 429}.get(upstream.status, 503))
                last_progress = time.monotonic()
                expected_type = "text/event-stream" if stream else "application/json"
                if upstream.headers.get_content_type() != expected_type:
                    raise InferenceError(502)
                if stream:
                    handler.send_response(200)
                    handler.send_header("Content-Type", "text/event-stream")
                    handler.send_header("Cache-Control", "no-store")
                    handler.send_header("X-Content-Type-Options", "nosniff")
                    handler.send_header("X-Accel-Buffering", "no")
                    handler.send_header("Connection", "close")
                    handler.end_headers()
                    started_stream = True
                    size = 0
                    while True:
                        line = upstream.readline(MAX_EVENT + 1)
                        check_failure()
                        size += len(line)
                        if not line or len(line) > MAX_EVENT or size > MAX_REPLY:
                            raise InferenceError(502)
                        last_progress = time.monotonic()
                        if not line.startswith(b"data: "):
                            continue
                        text = line[6:].strip()
                        if text == b"[DONE]":
                            handler.wfile.write(b"data: [DONE]\n\n")
                            break
                        event = json.loads(text)
                        if not isinstance(event, dict) or "error" in event:
                            raise InferenceError(502)
                        if "ttft_ms" not in usage and _generated_content(event):
                            usage["ttft_ms"] = int((time.monotonic() - started) * 1000)
                        if event.get("usage"):
                            usage["input_tokens"], usage["output_tokens"] = _usage(event)
                            if not include_usage and not event.get("choices"):
                                continue
                            if not include_usage:
                                event.pop("usage")
                        handler.wfile.write(b"data: " + _json_bytes(event) + b"\n\n")
                else:
                    body = upstream.read(MAX_REPLY + 1)
                    check_failure()
                    if len(body) > MAX_REPLY:
                        raise InferenceError(502)
                    result = json.loads(body)
                    if not isinstance(result, dict) or "error" in result:
                        raise InferenceError(502)
                    if route == "/models":
                        if not any(model.get("id") == profile.model for model in result.get("data", [])):
                            raise InferenceError(503)
                        # vLLM model records can contain absolute cache paths.
                        result = {"object": "list", "data": [
                            {"id": profile.model, "object": "model", "created": 0, "owned_by": "coresome"}
                        ]}
                    else:
                        usage["input_tokens"], usage["output_tokens"] = _usage(result)
                    handler.send_json(200, result)
                usage["outcome"] = "success"
        except (OSError, HTTPException, ValueError, AttributeError, TypeError, RecursionError, InferenceError) as error:
            if failure:
                usage["outcome"] = failure
            if started_stream:
                if isinstance(error, (BrokenPipeError, ConnectionResetError)):
                    usage["outcome"] = failure or "canceled"
                elif failure != "canceled":
                    try:
                        event = InferenceError(504 if failure == "timeout" else 502).payload
                        handler.wfile.write(b"data: " + _json_bytes(event) + b"\n\n")
                    except OSError:
                        pass
                return
            check_failure()
            if isinstance(error, InferenceError):
                raise
            if not received_headers:
                # A confirmed Stop/Start can replace the SSH port and revoke the
                # lease. Drop this failed transport and let the next call resolve it.
                with lease_lock:
                    self.leases.release(lease_id, expected=lease, revoke=False)
                raise InferenceError(503) from error
            raise InferenceError(502) from error
        finally:
            finished.set()
            process.kill()
            process.wait(timeout=2)
            if process.stdin:
                try:
                    process.stdin.close()
                except BrokenPipeError:
                    pass
            if process.stdout:
                process.stdout.close()
