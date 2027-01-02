"""One BF16 Wan trajectory. Keep the two branches one device apart on the same weights."""
from copy import copy
import time

import torch

from meters import Meter
from overlap import Pair


class Wave:
    def __init__(self):
        self.pair = Pair()

    def control(self, model, x, route, emb, image, check, digest):
        """Serial comparison at an expert's first input, outside the timed continuation."""
        model.meter.live = False
        start = time.monotonic()
        values = [model.predict(x, route["t"], text, image, check) for text in emb]
        seconds = time.monotonic() - start
        detail = model.meter.collect()
        return dict(initial=digest(x), predictions=[digest(v) for v in values],
                    seconds=seconds, hops=detail["hops"])

    def predict(self, model, x, route, emb, image, check):
        if len(emb) != 2 or model.order != sorted(model.order) or len(model.calls) not in (2, 3):
            raise ValueError("Check branch count and contiguous partitioning")
        # Only the read-only weights and rotary tables are shared. Each worker
        # records its own device events. Combine the two logs in guidance order.
        def branch(index):
            with torch.inference_mode(), torch.cuda.device(0):
                view = copy(model)
                view.calls = [0] * len(model.calls)
                view.phase = model.phase.copy()
                view.meter = Meter()
                view.meter.live = model.meter.live
                view.start_stage = self.pair.start_stage
                result = view.predict(x, route["t"], emb[index], image, check)
                return result, view.calls, view.meter

        result = []
        for output, counts, meter in self.pair.run(branch):
            if counts != [model.order.count(i) for i in range(len(model.calls))]:
                raise ValueError("Incomplete branch")
            for i, count in enumerate(counts):
                model.calls[i] += count
            model.meter.edges.extend(meter.edges)
            model.meter.events.extend(meter.events)
            result.append(output)
        return result

    def close(self):
        self.pair.close()
