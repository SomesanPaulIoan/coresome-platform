"""Candidate browser application and fixed native Ollama comparison."""

import json
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


MODEL = "qwen2.5:0.5b"


def request(port, path, body=None, timeout=5):
    data = json.dumps(body).encode() if body is not None else None
    return urllib.request.urlopen(urllib.request.Request(
        f"http://127.0.0.1:{port}{path}", data=data, headers={"Content-Type": "application/json"},
    ), timeout=timeout)


def measure_native_cold():
    body = {"model": MODEL, "prompt": "One color:", "raw": True, "stream": True,
            "options": {"num_predict": 8, "num_ctx": 1024}}
    start = time.monotonic()
    measured = {}
    try:
        with request(11434, "/api/generate", body, timeout=65) as response:
            for raw in response:
                event = json.loads(raw)
                if event.get("response") and "first_text_seconds" not in measured:
                    measured["first_text_seconds"] = round(time.monotonic() - start, 3)
                if event.get("done") is True:
                    measured["output_tokens"] = event.get("eval_count")
                    break
    except (TimeoutError, urllib.error.URLError):
        measured["timed_out"] = True
    measured["wall_seconds"] = round(time.monotonic() - start, 3)
    return measured


def measure():
    with request(11434, "/api/version") as response:
        version = json.load(response)["version"]
    measured = {"ollama_version": version}
    if NATIVE_FIRST:
        measured["native_first_request"] = measure_native_cold()
    with tempfile.TemporaryDirectory(prefix="playground-", dir="/workspace") as temporary:
        root = Path(temporary)
        for name, content in MODULES.items():
            (root / name).write_text(content)
        process = subprocess.Popen([sys.executable, "-B", "-c",
                                    "import faulthandler, signal; import application_server as app; "
                                    "dump=open('threads.txt', 'w'); "
                                    "faulthandler.register(signal.SIGUSR1, file=dump); "
                                    "app.APP_PORT=8901; app.CHAT_DEADLINE=130; app.main()"],
                                   cwd=root, stdout=subprocess.DEVNULL)
        try:
            for attempt in range(20):
                try:
                    with request(8901, "/api/meta") as response:
                        meta = json.load(response)
                    if meta["streaming_chat"] and any(item["id"] == MODEL and item["state"] == "ready" for item in meta["models"]):
                        break
                except (OSError, urllib.error.URLError):
                    pass
                time.sleep(0.5)
            else:
                raise RuntimeError("The isolated managed application is not ready.")
            messages = [{"role": "system", "content": "Answer very briefly."},
                        {"role": "user", "content": "Name one color found in a rainbow."}]
            started = time.monotonic()
            text = ""
            packets = 0
            diagnostic = threading.Timer(45, process.send_signal, (signal.SIGUSR1,))
            diagnostic.start()
            try:
                with request(8901, "/api/chat/stream", {"model": MODEL, "messages": messages, "max_tokens": 16},
                             timeout=140) as response:
                    for raw in response:
                        event = json.loads(raw)
                        if event["type"] == "loading":
                            measured["loading_event_seconds"] = round(time.monotonic() - started, 3)
                        if event["type"] == "delta":
                            text += event["text"]
                            packets += 1
                            measured.setdefault("first_visible_text_seconds", round(time.monotonic() - started, 3))
                        if event["type"] in ("done", "error"):
                            measured["terminal_event"] = event
                            break
            finally:
                diagnostic.cancel()
                diagnostic.join()
            measured.update(managed_elapsed_seconds=round(time.monotonic() - started, 3), delta_events=packets,
                            managed_passed=bool(packets and text.strip() and measured.get("terminal_event", {}).get("type") == "done"))
            if measured["managed_passed"] and meta.get("chat_history"):
                history = "/api/chat/history?model=" + urllib.parse.quote(MODEL)
                with request(8901, history) as response:
                    saved = json.load(response)["messages"]
                if saved != [*messages, {"role": "assistant", "content": text}]:
                    raise RuntimeError("The completed streamed conversation was not restored.")
                if meta.get("named_conversations"):
                    def change(action, **changes):
                        with request(8901, history) as response:
                            version = json.load(response)["version"]
                        with request(8901, "/api/chat/history", {"model": MODEL, "version": version,
                                                                 "action": action, **changes}) as response:
                            return json.load(response)

                    new = change("create", name="Second conversation")
                    assert not new["messages"] and len(new["chats"]) == 2
                    renamed = change("rename", name="Travel")
                    assert renamed["chats"][-1]["name"] == "Travel"
                    assert change("open", id="main")["messages"] == saved
                    assert not change("open", id=new["active"])["messages"]
                    assert change("delete", id=new["active"])["messages"] == saved
                    measured["named_create_rename_switch_delete"] = True
                with request(8901, "/api/chat/history/clear", {"model": MODEL}) as response:
                    assert json.load(response)["cleared"]
                with request(8901, history) as response:
                    assert not json.load(response)["messages"]
                measured["durable_history_roundtrip_and_clear"] = True
            diagnostics = []
            if not measured["managed_passed"]:
                for trace in (root / "threads.txt").read_text().split("\n\n"):
                    if "in _run_playground" in trace:
                        measured["managed_worker_at_45_seconds"] = [
                            {"module": Path(module).name, "line": int(line), "function": name}
                            for module, line, name in re.findall(r'File "([^"]+)", line (\d+) in (\w+)', trace)
                        ]
                for route, payload in (
                    ("/api/generate", {"prompt": "One color:", "raw": True}),
                    ("/api/chat", {"messages": messages, "options": {"num_predict": 16, "num_ctx": 1024}}),
                    ("/api/chat", {"messages": messages, "options": {"num_predict": 16, "num_ctx": 1024,
                                                                     "temperature": 0, "seed": 12}}),
                ):
                    started = time.monotonic()
                    stream = {"model": MODEL, "stream": True, "options": {"num_predict": 8, "num_ctx": 1024}, **payload}
                    result = {"route": route}
                    result["options"] = stream["options"]
                    try:
                        with request(11434, route, stream, timeout=35) as response:
                            for raw in response:
                                event = json.loads(raw)
                                if event.get("done") is True:
                                    result["output_tokens"] = event.get("eval_count")
                                    result["status"] = "complete"
                                    break
                                if event.get("error"):
                                    result["status"] = "engine_error"
                                    break
                    except (TimeoutError, urllib.error.URLError):
                        result["status"] = "upstream_timeout"
                    result["elapsed_seconds"] = round(time.monotonic() - started, 3)
                    diagnostics.append(result)
            measured["native_diagnostics"] = diagnostics
            with request(11434, "/api/ps") as response:
                measured["loaded_models"] = [{key: row.get(key) for key in ("model", "size", "size_vram", "context_length")}
                                             for row in json.load(response).get("models", [])]
            print("CORESOME_QUALIFICATION_JSON=" + json.dumps(measured))
        finally:
            process.terminate()
            process.wait(timeout=10)


measure()
