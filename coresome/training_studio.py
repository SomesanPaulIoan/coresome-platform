"""Single-device adapter jobs in an existing encrypted training workspace."""

import hashlib
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

if __package__:
    from .creator_media import open_owned
    from examples.training_dataset import load_dataset, rendered_chat_rows
else:
    from creator_media import open_owned
    from training_dataset import load_dataset, rendered_chat_rows


MODEL = Path("/opt/coresome/models/qwen3-0.6b")
MODEL_REVISION = "c1899de289a04d12100db370d81485cdf75e47ca"
MAX_DATASET_BYTES = 16 * 1024**2
MAX_RUNS = 50
DATASET_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,170}\.(?:jsonl|json|csv)", re.I)
ARTIFACTS = {"adapter_model.safetensors", "adapter_config.json", "training-result.json", "training-contract.json"}

# Keep a trainer from continuing silently if the application process exits.
CHILD = """
import ctypes
import os
import runpy
import signal
import sys
parent = int(sys.argv.pop(1))
if ctypes.CDLL(None).prctl(1, signal.SIGTERM, 0, 0, 0) != 0 or os.getppid() != parent:
    raise SystemExit(1)
script = sys.argv.pop(1)
sys.argv[0] = script
runpy.run_path(script, run_name="__main__")
"""


class Busy(ValueError):
    pass


def _id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{32}", value):
        raise ValueError("Invalid training run identifier.")
    return value


def _write(path, value):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8", delete=False) as staged:
        temp = Path(staged.name)
        try:
            json.dump(value, staged, allow_nan=False)
            staged.flush()
            os.fsync(staged.fileno())
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def _options(body):
    bounds = {"steps": (1, 200, 12), "checkpoint_steps": (1, 50, 4), "sequence_length": (64, 512, 128),
              "rank": (4, 16, 8), "seed": (0, 2**31 - 1, 42), "validation_percent": (10, 40, 20)}
    settings = {}
    for key, (low, high, default) in bounds.items():
        value = body.get(key, default)
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f"{key.replace('_', ' ').capitalize()} must be between {low} and {high}.")
        settings[key] = value
    rate = body.get("learning_rate", 0.0002)
    if type(rate) not in (int, float) or not math.isfinite(rate) or not 1e-6 <= rate <= 1e-3:
        raise ValueError("Learning rate must be between 0.000001 and 0.001.")
    if settings["rank"] not in (4, 8, 16) or settings["checkpoint_steps"] > settings["steps"]:
        raise ValueError("Select rank 4, 8 or 16 and a checkpoint interval within the planned steps.")
    column_names = body.get("columns")
    if column_names is not None and (not isinstance(column_names, list) or len(column_names) != 2 or
                                     any(not isinstance(item, str) or not 1 <= len(item) <= 64 for item in column_names)):
        raise ValueError("Provide the instruction and response column names.")
    settings.update(learning_rate=rate, columns=column_names)
    return settings


class TrainingStudio:
    def __init__(self, base, trainer, *, method="lora"):
        if method not in ("lora", "qlora"):
            raise ValueError("The training method is unavailable for this instance.")
        self.base = Path(base)
        self.trainer = Path(trainer)
        self.method = method
        self.lock = threading.RLock()
        self.process = None
        self.active_id = None
        self.base.mkdir(mode=0o700, exist_ok=True)
        for folder in ("input", "runs"):
            (self.base / folder).mkdir(mode=0o700, exist_ok=True)
        if any(path.is_symlink() for path in (self.base, self.base / "input", self.base / "runs")):
            raise ValueError("Training workspace directories must be real directories.")
        for path in self._records():
            saved = self._read(path.parent.name)
            if saved["state"] in ("running", "stopping"):
                saved.update(state="interrupted", finished_at=time.time())
                _write(path, saved)

    def _records(self):
        return sorted((self.base / "runs").glob("[a-f0-9]*/run.json"))[:MAX_RUNS]

    def _path(self, run_id):
        folder = self.base / "runs" / _id(run_id)
        if folder.is_symlink():
            raise FileNotFoundError("Training run not found.")
        return folder

    def _read(self, run_id, filename="run.json"):
        root = self._path(run_id)
        with open_owned(root, filename) as stream:
            return json.loads(stream.read(384 * 1024))

    def _dataset(self, body):
        name = body.get("file")
        if not isinstance(name, str) or not DATASET_NAME.fullmatch(name):
            raise ValueError("Choose a JSON, JSONL or CSV dataset from Inputs.")
        with open_owned(self.base, "input", name) as stream:
            data = stream.read(MAX_DATASET_BYTES + 1)
        if not data or len(data) > MAX_DATASET_BYTES:
            raise ValueError("Choose a non-empty dataset up to 16 MiB.")
        return data, Path(name).suffix.lower()

    def validate(self, body):
        if not self.lock.acquire(blocking=False):
            raise Busy("Training Studio is preparing another request.")
        try:
            options = _options(body)
            data, suffix = self._dataset(body)
            with tempfile.NamedTemporaryFile(dir=self.base, suffix=suffix) as copy:
                copy.write(data)
                copy.flush()
                train, holdout, summary = load_dataset(copy.name, columns=options["columns"],
                                                       validation_percent=options["validation_percent"], seed=options["seed"])
            measures = {}
            if train and not summary["invalid"]:
                from transformers import AutoTokenizer

                tokenizer = AutoTokenizer.from_pretrained(MODEL, local_files_only=True, trust_remote_code=False)
                for name, split in (("training", train), ("validation", holdout)):
                    if split:
                        _, lengths = rendered_chat_rows(tokenizer, split)
                        measures[name] = {
                            "minimum": min(lengths), "maximum": max(lengths), "mean": round(sum(lengths) / len(lengths), 2),
                            "over_limit": sum(length > options["sequence_length"] for length in lengths),
                        }
            return {**summary, "token_lengths": measures, "preview": train[:3]}
        finally:
            self.lock.release()

    def list(self):
        with self.lock:
            values = [self._read(path.parent.name) for path in self._records()]
            return {"runs": sorted(values, key=lambda run: run["created_at"], reverse=True)}

    def detail(self, run_id):
        with self.lock:
            result = self._read(run_id)
            root = self._path(run_id) / "output"
            for name, key in (("training-progress.json", "progress"), ("training-result.json", "result")):
                try:
                    with open_owned(root, name) as stream:
                        if (result["state"] in ("running", "stopping")
                                and os.fstat(stream.fileno()).st_mtime < result["started_at"]):
                            continue  # The previous attempt's progress is stale during reload.
                        result[key] = json.loads(stream.read(384 * 1024))
                except FileNotFoundError:
                    pass
            artifacts = []
            if root.is_dir() and not root.is_symlink():
                for path in sorted(root.iterdir()):
                    if path.name in ARTIFACTS and path.is_file() and not path.is_symlink():
                        artifacts.append({"name": path.name, "bytes": path.stat().st_size})
            result["artifacts"] = artifacts
            return result

    def start(self, body):
        run_id = _id(body.get("id"))
        with self.lock:
            root = self._path(run_id)
            options = _options(body)
            data, suffix = self._dataset(body)
            fingerprint = hashlib.sha256(data).hexdigest()
            if root.exists():
                run = self._read(run_id)
                if run["options"] != options or run["dataset_sha256"] != fingerprint:
                    raise Busy("This training request was already used with different settings.")
                return run
            if self.process is not None:
                raise Busy("Only one training job can run in this instance.")
            if not self.trainer.is_file() or not (MODEL / "model.safetensors").is_file() or not os.statvfs(MODEL).f_flag & os.ST_RDONLY:
                raise FileNotFoundError("The qualified training runtime is unavailable.")
            summary = self.validate(body)
            if summary["sha256"] != fingerprint or summary["invalid"] or summary["training_rows"] < 2:
                raise ValueError("Validate the dataset first. At least two valid unique training records are required.")
            if any(row["over_limit"] for row in summary["token_lengths"].values()):
                raise ValueError("Some records exceed the selected sequence length. Adjust the dataset or the sequence length.")
            if len(self._records()) >= MAX_RUNS:
                raise ValueError("This workspace reached its 50-run history limit.")
            disk = shutil.disk_usage(self.base)
            if disk.free - 512 * 1024**2 < disk.total // 5:
                raise ValueError("Free some workspace space before training.")
            root.mkdir(mode=0o700)
            dataset = "dataset" + suffix
            (root / dataset).write_bytes(data)
            run = {"id": run_id, "options": options, "dataset": dataset, "dataset_sha256": fingerprint,
                   "model": "Qwen3 0.6B", "base_revision": MODEL_REVISION,
                   "method": "QLoRA" if self.method == "qlora" else "LoRA",
                   "created_at": time.time(), "state": "starting"}
            self._launch(root, run, resume=False)
            return run

    def cancel(self, run_id):
        with self.lock:
            run = self._read(run_id)
            if self.active_id == run_id and self.process is not None and self.process.poll() is None:
                run["state"] = "stopping"
                _write(self._path(run_id) / "run.json", run)
                self.process.send_signal(signal.SIGINT)
            return run

    def resume(self, run_id, body):
        with self.lock:
            run = self._read(run_id)
            if self.process is not None:
                raise Busy("Wait for the current training job to finish.")
            root = self._path(run_id)
            if run["state"] not in ("interrupted", "completed", "failed"):
                raise Busy("This run cannot be resumed.")
            steps = body.get("steps")
            if type(steps) is not int or not run["options"]["steps"] <= steps <= 200:
                raise ValueError("Choose a resumed step budget at or above the original planned steps, up to 200.")
            state = root / "output"
            if state.is_symlink():
                raise ValueError("This run has no completed checkpoint.")
            latest = max((int(path.name[11:]) for path in state.glob("checkpoint-*")
                          if re.fullmatch(r"checkpoint-[0-9]+", path.name) and not path.is_symlink()
                          and (path / "trainer_state.json").is_file()
                          and (path / "adapter_model.safetensors").is_file()), default=None)
            if latest is None:
                raise ValueError("This run has no completed checkpoint.")
            completed = max(latest, run["options"]["steps"] if run["state"] == "completed" else 0)
            if steps <= completed:
                if completed >= 200:
                    raise ValueError("This run has reached the 200-step limit. Start a new run.")
                raise ValueError(f"Choose a total of {completed + 1}–200 steps to continue this run.")
            with open_owned(root, run["dataset"]) as source:
                if hashlib.file_digest(source, "sha256").hexdigest() != run["dataset_sha256"]:
                    raise ValueError("The run's saved dataset has changed. Start a new run instead.")
            run["options"]["steps"] = steps
            self._launch(root, run, resume=True)
            return run

    def _launch(self, root, run, *, resume):
        options = run["options"]
        if run["method"].lower() != self.method:
            raise ValueError("The checkpoint needs an instance with its original training method.")
        command = [
            sys.executable, "-B", "-c", CHILD, str(os.getpid()), str(self.trainer),
            "--dataset", str(root / run["dataset"]), "--mode", self.method, "--model-path", str(MODEL),
            "--output-dir", str(root / "output"), "--max-steps", str(options["steps"]),
            "--save-steps", str(options["checkpoint_steps"]), "--max-length", str(options["sequence_length"]),
            "--rank", str(options["rank"]), "--learning-rate", str(options["learning_rate"]),
            "--seed", str(options["seed"]), "--validation-percent", str(options["validation_percent"]),
        ]
        if options["columns"]:
            command.extend(["--columns", *options["columns"]])
        if resume:
            command.extend(("--resume", "latest"))
        run.update(state="running", started_at=time.time(), finished_at=None)
        _write(root / "run.json", run)
        try:
            self.process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=self.trainer.parent,
                                            env={**os.environ, "PYTHONPATH": str(self.trainer.parent)})
        except OSError:
            run.update(state="failed", finished_at=time.time())
            _write(root / "run.json", run)
            raise
        self.active_id = run["id"]
        threading.Thread(target=self._finish, args=(self.process, run["id"]), daemon=True).start()

    def _finish(self, process, run_id):
        code = process.wait()
        with self.lock:
            try:
                run = self._read(run_id)
                state = "interrupted" if run["state"] == "stopping" else "completed" if code == 0 else "failed"
                run.update(state=state, finished_at=time.time())
                _write(self._path(run_id) / "run.json", run)
            finally:
                self.process = None
                self.active_id = None

    def artifact(self, run_id, filename):
        run = self._read(run_id)
        if filename not in ARTIFACTS or run["state"] not in ("interrupted", "completed"):
            raise FileNotFoundError("Training artifact not found.")
        return open_owned(self._path(run_id), "output", filename)
