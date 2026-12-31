"""Private immutable licensed inputs fetched inside each metered session."""
import time


def prepare(params,batches,report,artifact,check):
    from weights import receive
    report["inputs"]=params["verified"]
    timing={}
    for model in params["verified"]:
        start=time.monotonic()
        report["phase"]="fetch "+model[0]
        receive(model,check)
        timing[model[0]]=time.monotonic()-start
    report["phase"]="workers"
    return dict(fetch_s=timing)
