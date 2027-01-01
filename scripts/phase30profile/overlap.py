"""Private, two-device launch schedule. Preserve the order and weights of all 48 blocks."""
from concurrent.futures import ThreadPoolExecutor
from itertools import groupby
from threading import Barrier,local


def stages(order):
    start=0
    for slot,items in groupby(order):
        stop=start+sum(1 for _ in items)
        yield start,stop,slot
        start=stop


def placement(width):
    if width not in (6,12,24):
        raise ValueError("Require complete passes over both slots")
    return [i//width%2 for i in range(48)]


class Pair:
    """Start the negative stream one stage later. Never put two active blocks on one GPU."""
    def __init__(self):
        self.state=local()
        self.pool=ThreadPoolExecutor(max_workers=2)

    def start_stage(self):
        if getattr(self.state,"pending",None) is not None:
            self.state.pending.wait()

    def run(self,fn):
        barrier=Barrier(2,timeout=240)
        def branch(role):
            self.state.pending=barrier
            try:
                if role==1:
                    barrier.wait()
                result=fn(role)
                if role==0:
                    barrier.wait()
                return result
            except BaseException:
                barrier.abort()
                raise
            finally:
                self.state.pending=None
        left,right=[self.pool.submit(branch,i) for i in (0,1)]
        errors=[]
        values=[]
        for future in (left,right):
            try:
                values.append(future.result())
            except BaseException as e:
                errors.append(e)
        if errors:
            from threading import BrokenBarrierError
            raise next((e for e in errors if not isinstance(e,BrokenBarrierError)),errors[0])
        return values

    def close(self):
        self.pool.shutdown(wait=True)
