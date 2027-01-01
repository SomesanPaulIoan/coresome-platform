"""Profile one real transformer block on the shared GPU timeline, outside the timed trial."""
from threading import Barrier

import torch

from timeline import trace


class BlockCapture:
    def __init__(self, core):
        self.core = core
        self.saved = {}
        self.outputs = {}
        self.original = core.block

    def capture(self, x, *args):
        device = x.device.index
        first = device not in self.saved
        if first:
            # First block parameters are resident. Later two-page buffers are reused.
            self.saved[device] = (x.clone(), *args)
        result = self.original(x, *args)
        if first:
            self.outputs[device] = result.clone()
        return result

    def profile(self, pool, check):
        if set(self.saved) != {0, 1} or set(self.outputs) != {0, 1}:
            raise ValueError("Both original branches must be present")
        check()
        gate = Barrier(2, timeout=30)
        def replay(i):
            with torch.inference_mode(), torch.cuda.device(i):
                x, *args = self.saved[i]
                gate.wait()
                result = self.original(x, *args)
                torch.cuda.synchronize(i)
                return result
        results = []
        def work():
            tasks = [pool.submit(replay, i) for i in range(2)]
            results.extend(f.result() for f in tasks)
        stats = trace(work)
        if stats["available"] and len(results) != 2:
            raise ValueError("Missing physical trace")
        for i, out in enumerate(results):
            if not torch.equal(out, self.outputs[i]):
                raise ValueError("Replayed block differs")
        check()
        return dict(block=0, exact_replays=len(results), scope="first real block only", timeline=stats)
