"""Create an isolated variant of the archived equations without modifying any live worker."""
from scripts.phase29audit.cases import replace


def split_sources(core, dense):
    # First projection pass stays complete, retaining all clean and generated keys for every query.
    dense = replace(dense, "p,bias,scale,gate):", "p,bias,scale,gate,window=None):")
    dense = replace(dense, "        a,b,c=project(sl,pos)\n        q=", """        if window is not None and not window.start<=sl.start<window.stop:
            continue
        a,b,c=project(sl,pos)
        q=""")
    core = replace(core, "def block(x,y,clock,rope,context_tokens,area,p):",
                   "def block(x,y,clock,rope,context_tokens,area,p,window=None):")
    core = replace(core, ",area,p,bias,scale,gate)", ",area,p,bias,scale,gate,window)")
    # Cross-attention chunks start at context_tokens. Preserve the original GEMM dimensions
    # on the one straddling chunk. Only rows owned by this branch enter its residual slice.
    core = replace(core, "            yield slice(i,end),", """            if window is not None and (i>=window.stop or end<=window.start):
                continue
            yield slice(i,end),""")
    compile(core, "core.py", "exec")
    compile(dense, "dense.py", "exec")
    return core, dense


def prepare(task):
    from pathlib import Path
    from scripts.dual.compose import prepare as guided

    guided(task)
    task.mode = "cooperative"
    task.limit = 4400
    for name in ("cooperate.py", "sequence.py"):
        task.add(Path(__file__).with_name(name))
    files = task.files
    a, b = split_sources(files["core.py"].decode(), files["dense.py"].decode())
    files["core.py"], files["dense.py"] = a.encode(), b.encode()
    # Keep the original loader, immutable adapter mapping, VAE and native output method.
    case = files["setup_case.py"].decode()
    case = replace(case, "    core.block=measured_block", "    core.block=block")
    start = case.index('    report["micro"]={}')
    end = case.index('    base=params["checkpoint"]', start)
    files["setup_case.py"] = (case[:start] + case[end:]).encode()
    controls = files["guidance.py"].decode()
    start = controls.index("        for frames, order in")
    controls = controls[:start] + """        import distill
        return pending, distill.trial(core, params, towers, pool, emb, initial, report,
                                      artifact, check, measure, deadline, pending)
"""
    files["guidance.py"] = controls.encode()
    src = files["distill.py"].decode()
    start = src.index('        job = params["shots"][0]')
    end = src.index('    finally:\n        core.linear = base', start)
    src = src[:start] + """        from cooperate import test
        return test(core, params, towers, pool, emb, initial, report,
                    artifact, check, measure, deadline, pending)
""" + src[end:]
    src = replace(src, '        report["adapter_outcome"] = "deferred at time guard"\n        return\n',
                  '        report["adapter_outcome"] = "deferred at time guard"\n        return True\n')
    files["distill.py"] = src.encode()
    for name, value in files.items():
        if name.endswith(".py"):
            compile(value, name, "exec")


def reference(folder, rig):
    from scripts.dual.results import audit
    if not folder:
        raise ValueError("A completed two-device adapter reference is required")
    result = audit(folder)
    if result["rig"] != rig or result["adapter_outcome"] != "returned":
        raise ValueError("Require the adapter on the same host")
    runs = [r for r in result["runs"] if r["name"].startswith("step16-")]
    if len(runs) != 2 or any(r["video"]["repeats"] for r in runs):
        raise ValueError("Review failed or repeated reference frames")
    return result
