"""NVML sampled PCIe throughput in KB/s. Missing metrics remain unavailable."""
import ctypes as c
from statistics import median


def reader(expected):
    try:
        lib=c.CDLL("libnvidia-ml.so.1")
        if lib.nvmlInit_v2()!=0:
            return {}
        handles={}
        for uid in expected:
            dev=c.c_void_p()
            if lib.nvmlDeviceGetHandleByUUID(uid.encode("ascii"),c.byref(dev))==0:
                handles[uid]=dev
    except (AttributeError,OSError):
        return {}
    def sample(uid):
        values=[]
        for counter in (0,1):
            v=c.c_uint()
            try:
                status=lib.nvmlDeviceGetPcieThroughput(handles[uid],counter,c.byref(v))
            except AttributeError:
                return None
            if status:
                return None
            values.append(v.value)
        return values
    return {uid:sample for uid in handles}


def stats(samples):
    pairs=[p for p in samples if p is not None]
    if not pairs:
        return None
    return dict(observations=len(pairs),median_kB_s=[median(v) for v in zip(*pairs)],
                peak_kB_s=[max(v) for v in zip(*pairs)])
