"""One projection per timed call. Include the replicated result in both two-slot layouts."""
import torch
from torch.nn.functional import linear


def projections(x, weight, measure, compare, exchange, check):
    # Input placement and sharded weights are warm in all cases. Stage the initial
    # copies through the host even when peer access is reported available.
    xs = [x, x.cpu().to(1)]
    parts = [[t.contiguous().cpu().to(i) for i,t in enumerate(weight.chunk(2,dim=d))] for d in (0,1)]
    expected = linear(x,weight)
    targets = [expected,expected.cpu().to(1)]
    tables = {}
    def baseline():
        return [linear(x,weight)]
    tables["one_projection"] = measure(baseline,check,7)
    for axis, key in enumerate(("output_split_gather", "input_split_reduce")):
        transport = exchange()
        def run():
            transport.payload = 0
            local = []
            for slot in range(2):
                with torch.cuda.device(slot):
                    source = xs[slot] if axis==0 else xs[slot].chunk(2,dim=-1)[slot]
                    local.append(linear(source,parts[axis][slot]))
            peers = transport.exchange(local)
            if axis==0:
                return [torch.cat((local[0],peers[0]),-1),torch.cat((peers[1],local[1]),-1)]
            return [(v.float()+p.float()).to(v.dtype) for v,p in zip(local,peers,strict=True)]
        tables[key] = measure(run,check,7)
        tables[key].update(errors=compare(run(),targets),logical_bytes=transport.payload)
    return tables
