"""Augment the approved in-rental probe. Retain the original deadline and independent temperature trip."""
import inspect

from scripts.phase29audit.cases import replace


def summarize(rows,slot,start,stop):
    from statistics import median
    r=[item[slot] for item in rows]
    if not r:
        return None
    stamps=[v[9] for v in r]
    watts=[v[3] for v in r]
    coverage=stamps[-1]-stamps[0]
    gaps=[b-a for a,b in zip(stamps,stamps[1:])]
    if stamps[0]<start or stamps[-1]>stop or any(g<=0 for g in gaps):
        raise ValueError("Invalid sample order")
    def span(index):
        vals=[row[index] for row in r]
        return dict(low=min(vals),median=median(vals),high=max(vals))
    return dict(observed_joules=round(sum(dt*(a+b)/2 for dt,a,b in zip(gaps,watts,watts[1:])),2),
                observed_seconds=round(coverage,3),max_gap_seconds=round(max(gaps,default=0),3),
                uncovered_seconds=round(stop-start-coverage,3),sm_mhz=span(6),memory_mhz=span(7),
                watts=span(3),util_percent=span(1),used_mib=span(0),samples=len(r))


def augment(code):
    if 'for x in values.values()) < 80' not in code or 'or trip.is_set()' not in code:
        raise ValueError("Unrecognized safety policy")
    code=replace(code,'"power.draw,pcie.link.gen.current,pcie.link.width.current"',
                 '"power.draw,pcie.link.gen.current,pcie.link.width.current,clocks.current.sm,clocks.current.memory"')
    code=replace(code,"    return [values[k]+[links[k](k) if k in links else None] for k in expected]",
                 """    stamp=time.monotonic()
    return [values[k]+[links[k](k) if k in links else None,stamp] for k in expected]""")
    code=replace(code,"def measure(op):",inspect.getsource(summarize)+"\n\ndef measure(op):")
    code=replace(code,"    values = samples[index:] or [sample()]",
                 """    values = [row for row in samples[index:] if row[0][9]>=start] or [sample()]
    stop_at=time.monotonic()""")
    code=replace(code,"pcie_tx_rx=traffic.stats([s[i][6] for s in values])",
                 "profile=summarize(values,i,start,stop_at),pcie_tx_rx=traffic.stats([s[i][8] for s in values])")
    compile(code,"telemetry","exec")
    return code
