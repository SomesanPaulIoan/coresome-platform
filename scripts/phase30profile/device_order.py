"""Align driver samples to CUDA ordinals by full device UUID, including shuffled selections."""
import hashlib
import inspect


def device_uuids():
    # Driver enumeration only. Avoid a second PyTorch allocator or any active kernel.
    import ctypes
    import uuid

    driver = ctypes.CDLL("libcuda.so.1")

    def check(code):
        if code:
            raise RuntimeError("CUDA device enumeration failed")

    check(driver.cuInit(0))
    count = ctypes.c_int()
    check(driver.cuDeviceGetCount(ctypes.byref(count)))
    devices = []
    for i in range(count.value):
        device = ctypes.c_int()
        raw = (ctypes.c_ubyte * 16)()
        check(driver.cuDeviceGet(ctypes.byref(device), i))
        check(driver.cuDeviceGetUuid(ctypes.byref(raw), device))
        devices.append("GPU-" + str(uuid.UUID(bytes=bytes(raw))))
    return devices


def permutation(expected, actual):
    if not expected or len(set(expected)) != len(expected) or sorted(expected) != sorted(actual):
        raise ValueError("CUDA and reservation UUID sets differ")
    return [expected.index(uid) for uid in actual]


def validate_order(order, n):
    if (type(order) is not list or any(type(i) is not int for i in order)
            or n <= 0 or sorted(order) != list(range(n))):
        raise ValueError("Missing or invalid CUDA order")
    return order


def align(worker):
    """Update a future private probe only. Leave the historical program reproducible."""
    from scripts.phase29audit.cases import replace
    code = worker.probe
    before = "assert __debug__ and torch.cuda.device_count()==len(expected)"
    code = replace(code, before, inspect.getsource(device_uuids) + "\n" + inspect.getsource(permutation) +
                   "\n" + before + "\nsampling_uuids=device_uuids()\n"
                   "sampling_order=permutation(expected,sampling_uuids)")
    code = replace(code, "None,stamp] for k in expected]", "None,stamp] for k in sampling_uuids]")
    code = replace(code, "report=dict(exact_devices=True,files={}",
                   "report=dict(cuda_to_selection=sampling_order,exact_devices=True,files={}")
    compile(code, "<device-order>", "exec")
    worker.probe = code
    worker.digest = hashlib.sha256(code.encode()).hexdigest()
    return worker
