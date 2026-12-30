"""Run inside a qualified Ubuntu + CUDA allocation through its authenticated SSH console."""
import ctypes as c
import json
from pathlib import Path
import uuid

# Batch inference for a two-neuron ReLU network. The scalar output is
# ReLU(x-y) + ReLU(y-x). Its threshold classifies unequal input bits.
PTX = b"""
.version 7.0
.target sm_70
.address_size 64
.visible .entry forward(.param .u64 results) {
    .reg .u32 %r<7>;
    .reg .u64 %a<4>;
    .reg .f32 %f<7>;
    ld.param.u64 %a0, [results];
    mov.u32 %r0, %ctaid.x;
    mov.u32 %r1, %ntid.x;
    mov.u32 %r2, %tid.x;
    mad.lo.u32 %r3, %r0, %r1, %r2;
    and.b32 %r4, %r3, 1;
    shr.u32 %r5, %r3, 1;
    and.b32 %r6, %r5, 1;
    cvt.rn.f32.u32 %f0, %r4;
    cvt.rn.f32.u32 %f1, %r6;
    sub.f32 %f2, %f0, %f1;
    sub.f32 %f3, %f1, %f0;
    max.f32 %f4, %f2, 0f00000000;
    max.f32 %f5, %f3, 0f00000000;
    add.f32 %f6, %f4, %f5;
    mul.wide.u32 %a1, %r3, 4;
    add.u64 %a2, %a0, %a1;
    st.global.f32 [%a2], %f6;
    ret;
}
"""
driver = c.CDLL("libcuda.so.1")


def check(name, *args):
    status = getattr(driver, name)(*args)
    if status:
        raise RuntimeError(f"{name} returned {status}")


check("cuInit", 0)
count = c.c_int()
check("cuDeviceGetCount", c.byref(count))
ids = []
for index in range(count.value):
    dev = c.c_int()
    ctx, module, function = c.c_void_p(), c.c_void_p(), c.c_void_p()
    raw = (c.c_ubyte*16)()
    check("cuDeviceGet", c.byref(dev), index)
    check("cuDeviceGetUuid_v2", c.byref(raw), dev)
    ids.append("GPU-" + str(uuid.UUID(bytes=bytes(raw))))
    check("cuDevicePrimaryCtxRetain", c.byref(ctx), dev)
    check("cuCtxSetCurrent", ctx)
    check("cuModuleLoadData", c.byref(module), PTX)
    check("cuModuleGetFunction", c.byref(function), module, b"forward")
    dest = c.c_uint64()
    output = (c.c_float*65536)()
    check("cuMemAlloc_v2", c.byref(dest), c.c_size_t(c.sizeof(output)))
    args = (c.c_void_p*1)(c.addressof(dest))
    check("cuLaunchKernel", function, 256, 1, 1, 256, 1, 1, 0, None, args, None)
    check("cuCtxSynchronize")
    check("cuMemcpyDtoH_v2", output, dest, c.c_size_t(c.sizeof(output)))
    assert all(v == ((i & 1) ^ ((i >> 1) & 1)) for i, v in enumerate(output))
    check("cuMemFree_v2", dest)
    check("cuModuleUnload", module)
    check("cuCtxSetCurrent", None)
    check("cuDevicePrimaryCtxRelease_v2", dev)

# An additional learned classifier, fitted on synthetic features using the
# already qualified PyTorch image. No external weights, network or downloads.
learned = []
if globals().get("PYTORCH"):
    import torch

    assert torch.cuda.device_count() == len(ids)
    torch.manual_seed(426)
    torch.set_num_threads(2)
    for index in range(len(ids)):
        device = torch.device("cuda", index)
        x = torch.randn(6144, 32, device=device)
        y = (x[:, :4].sum(dim=1) > 0).long()
        model = torch.nn.Sequential(torch.nn.Linear(32, 64), torch.nn.ReLU(), torch.nn.Linear(64, 2)).to(device)
        optimizer = torch.optim.Adam(model.parameters(), lr=0.01)
        for _ in range(60):
            optimizer.zero_grad(set_to_none=True)
            loss = torch.nn.functional.cross_entropy(model(x[:4096]), y[:4096])
            loss.backward()
            optimizer.step()
        model.eval()
        with torch.inference_mode():
            accuracy = float((model(x[4096:]).argmax(1) == y[4096:]).float().mean())
        assert accuracy > 0.94
        learned.append(round(accuracy, 5))

cpu, period = map(int, Path("/sys/fs/cgroup/cpu.max").read_text().split())
ram = int(Path("/sys/fs/cgroup/memory.max").read_text())
marker = Path("/workspace/cpu-qualification")
retained = marker.exists() and marker.read_text() == "complete"
if not retained:
    with marker.open("x") as f:
        f.write("complete")
print("CORESOME_QUALIFICATION_JSON="+json.dumps(dict(ids=ids, cpu=cpu/period, ram=ram,
      correct_predictions=65536*len(ids), retained=retained, held_out_accuracy=learned)))
