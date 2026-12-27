import { useEffect, useState, useSyncExternalStore } from "react";
import { operations, type Operation } from "./operations";

export function Activity({label, since, done, total, unit, phase = "running"}: {
  label: string; since?: number; done?: number; total?: number; unit?: string; phase?: Operation["phase"];
}) {
  const [start] = useState(Date.now);
  const [now, update] = useState(Date.now);
  const active = phase === "running";
  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(() => update(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [active]);
  const elapsed = Math.max(0, Math.floor((now - (since && Number.isFinite(since) ? since : start)) / 1000));
  const measured = total !== undefined && total > 0 && done !== undefined && done >= 0 && done <= total;
  return <div className="work-progress" data-phase={phase}>
    <div><strong role={phase === "failed" ? "alert" : "status"}>{label}{!active && " · " + phase}</strong>
      {active && <time role="timer" aria-label="Elapsed time">{Math.floor(elapsed/60)}:{String(elapsed%60).padStart(2,"0")}</time>}
    </div>
    {active && <progress aria-label={label} max={measured ? total : 1} value={measured ? done : undefined}/>}
    {active && measured && unit && <small>{done} of {total} {unit}</small>}
  </div>;
}

export function Operations() {
  const changes = useSyncExternalStore(operations.subscribe, operations.read);
  return changes.length ? <aside className="work-notices" aria-label="Activity">
    {[...changes].sort((a,b) => Number(b.phase === "running") - Number(a.phase === "running")).slice(0,3)
      .map(change => <Activity key={change.id} {...change}/>)}
  </aside> : null;
}
