"""Cooperate on one branch. Replicate exact K/V, split queries and exchange a complete residual per block."""
import threading
import time

import torch


def boundary(n, context, batch):
    if not 0 < context < n or batch <= 0 or n <= batch:
        raise ValueError("Invalid attention grid")
    # Each context query sees only context. All remaining queries see every key.
    def cost(i):
        return min(i, context)*context + max(i-context, 0)*n
    return min(range(batch, n, batch), key=lambda i: abs(2*cost(i) - cost(n)))


class Relay:
    """One immutable host slice per sender until both receivers confirm consumption."""

    def __init__(self, length, clean, width, dtype, batch, *, cuda=True, timeout=30):
        split = boundary(length, clean, batch)
        self.windows = (slice(0, split), slice(split, length))
        self.shape = (length, width)
        self.clean = clean
        self.cuda = cuda
        self.dtype = dtype
        self.barrier = threading.Barrier(2, timeout=timeout)
        self.stats = [[], []]
        self.host = [torch.empty(r.stop-r.start, width, dtype=dtype, device="cpu", pin_memory=cuda)
                     for r in self.windows]

    def _copy(self, dst, src):
        dst.copy_(src, non_blocking=self.cuda)
        if self.cuda:
            torch.cuda.current_stream().synchronize()

    def run(self, slot, block, x, *args):
        try:
            if slot not in (0, 1) or tuple(x.shape) != self.shape or x.dtype != self.dtype:
                raise ValueError("Unexpected branch")
            if x.is_cuda != self.cuda or self.cuda and (x.device.index != slot or torch.cuda.current_device() != slot):
                raise ValueError("Wrong residual device")
            if args[3] != self.clean:
                raise ValueError("Changed context")
            own, peer = self.windows[slot], self.windows[1-slot]
            block(x, *args, window=own)
            if self.cuda:
                torch.cuda.current_stream().synchronize()
            t = time.monotonic()
            self._copy(self.host[slot], x[own])
            sent = time.monotonic()
            self.barrier.wait()
            arrived = time.monotonic()
            self._copy(x[peer], self.host[1-slot])
            received = time.monotonic()
            self.barrier.wait()
            self.stats[slot].append(dict(d2h_s=sent-t, arrival_wait_s=arrived-sent,
                                         h2d_s=received-arrived, reuse_wait_s=time.monotonic()-received))
            return x
        except BaseException:
            self.barrier.abort()
            raise

    def summary(self, count):
        if not count or any(len(rows) != count for rows in self.stats):
            raise ValueError("Incomplete residual exchanges")
        return dict(split=self.windows[0].stop, layers=count,
                    bytes_each_direction=count*sum(x.nbytes for x in self.host),
                    boards=[{k:sum(r[k] for r in rows) for k in rows[0]} for rows in self.stats])
