import React, { useEffect, useState } from "react";
import { SlidersHorizontal, Thermometer } from "lucide-react";
import { api } from "./api";
import { useApi } from "./hooks";
import "./thermal.css";

type Reading = number | null;
type Point = [number, Reading, Reading, Reading, Reading];
type Limits = {
  recover: number;
  target: number;
  urgent: number;
  critical: number;
  margin: number;
  memory: number;
  hotspot: number;
};
type Event = {
  at: number;
  kind: string;
  reason: string;
  role: string;
  core: Reading;
  cap: Reading;
  draw: Reading;
  margin: Reading;
};
type Board = {
  uuid: string;
  host_id: string;
  model: string;
  state: string;
  instance_id?: string;
  commercial_qualified: boolean;
  operator_quarantine?: boolean;
  thermal?: {
    sample_at?: number;
    limits?: Limits;
    status: string;
    reason: string;
    role?: string;
    blocked: boolean;
    isolate: boolean;
    baseline: number;
    requested: number;
    enforced: number;
    core: Reading;
    margin: Reading;
    memory: Reading;
    hotspot: Reading;
    fan: Reading;
    draw: Reading;
    graphics_mhz: Reading;
    memory_mhz: Reading;
    trend: Reading;
    cool_seconds: number;
    admission_seconds?: number;
    cooling_advisory?: boolean;
    history?: Point[];
    events?: Event[];
    sw: boolean;
    hw: boolean;
    brake: boolean;
  };
};
export type ThermalData = { boards: Board[]; at: number };
const states: Record<string, string> = {
  healthy: "Healthy",
  protecting: "Healthy · adaptive",
  checking: "Cooling checks",
  urgent: "Urgent protection",
  critical: "Critical temperature",
  inspection: "Inspection required",
  unavailable: "Unavailable",
  recovering: "Healthy · restoring power",
};
const fmt = (n: Reading | undefined, unit = "") => (n == null ? "—" : Math.round(n) + unit);
const clock = (at: number) => new Date(at * 1000).toLocaleTimeString([], { hour12: false });
const model = (s: string) => s.replace(/^NVIDIA (GeForce )?/, "");
const label = (name?: string) =>
  name === "mining" ? "Pearl" : name === "ai" ? "AI rental" : name === "idle" ? "Idle" : "—";

function Trend({
  points,
  field,
  title,
  unit,
}: {
  points: Point[];
  field: 1 | 2;
  title: string;
  unit: string;
}) {
  const values = points.map((p) => p[field]).filter((v): v is number => v != null);
  if (!values.length) return <div>{title} · No samples</div>;
  const start = points[0][0],
    end = points[points.length - 1][0];
  const high = Math.ceil(Math.max(...values)) + 1,
    low = Math.floor(Math.min(...values)) - 1;
  const x = (p: Point) => 3 + ((p[0] - start) / Math.max(1, end - start)) * 374;
  const y = (v: number) => 72 - ((v - low) / (high - low)) * 68;
  const color = field === 1 ? "var(--amber)" : "var(--accent)";
  return (
    <figure>
      <figcaption>
        {title}
        <b>
          {fmt(Math.min(...values), unit)} – {fmt(Math.max(...values), unit)}
        </b>
      </figcaption>
      <svg
        role="img"
        aria-label={title + " from " + clock(start) + " to " + clock(end)}
        viewBox="0 0 380 78"
        preserveAspectRatio="none"
      >
        {[4, 38, 72].map((v) => (
          <line key={v} x1={0} y1={v} x2={380} y2={v} stroke="var(--border)" />
        ))}
        {points.map((p, i) => {
          const value = p[field],
            last = points[i - 1];
          if (value == null) return null;
          return (
            <g key={p[0]}>
              <title>
                {clock(p[0])} · {value}
                {unit}
              </title>
              {last && last[field] != null && p[0] - last[0] < 50 && (
                <line
                  x1={x(last)}
                  x2={x(p)}
                  y1={y(last[field])}
                  y2={y(value)}
                  stroke={color}
                  strokeWidth={2}
                />
              )}
              <circle cx={x(p)} cy={y(value)} r={2.2} fill={color} />
            </g>
          );
        })}
      </svg>
      <div>
        <time>{clock(start)}</time>
        <time>{clock(end)}</time>
      </div>
    </figure>
  );
}

function Thresholds({ board, limits, reload }: { board: Board; limits: Limits; reload: () => void }) {
  const [scope, setScope] = useState("gpu");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const fields = {
    recover: "Recover below",
    target: "Reduce above",
    urgent: "Urgent above",
    critical: "Isolate at",
    margin: "Minimum margin",
    memory: "Memory limit",
    hotspot: "Hotspot limit",
  };
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const changed = Object.fromEntries(
      (Object.keys(fields) as (keyof Limits)[])
        .filter((k) => Number(form.get(k)) !== limits[k])
        .map((k) => [k, Number(form.get(k))]),
    );
    if (!Object.keys(changed).length) return setMessage("Enter a stricter threshold.");
    setBusy(true);
    try {
      await api("/api/v1/admin/gpus/" + encodeURIComponent(board.uuid) + "/thermal-policy", {
        method: "POST",
        body: { scope, limits: changed, reason: form.get("reason"), confirm_gpu_uuid: form.get("confirm") },
      });
      setMessage("Saved. The next host heartbeat will apply the change.");
      reload();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Unable to save settings. Refresh and retry.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <details className="thermal-settings">
      <summary>
        <SlidersHorizontal size={14} /> Tighten thresholds
      </summary>
      <form onSubmit={submit}>
        <label>
          Apply to
          <select value={scope} onChange={(e) => setScope(e.target.value)}>
            <option value="gpu">Selected GPU</option>
            <option value="host">All GPUs on {board.host_id}</option>
          </select>
        </label>
        {(Object.keys(fields) as (keyof Limits)[]).map((k) => (
          <label key={k}>
            {fields[k]} °C
            <input
              required
              name={k}
              type="number"
              defaultValue={limits[k]}
              min={k === "margin" ? limits[k] : 45}
              max={k === "margin" ? 12 : limits[k]}
            />
          </label>
        ))}
        <label>
          Reason
          <input name="reason" minLength={3} maxLength={200} required />
        </label>
        <label>
          Confirm GPU UUID
          <input name="confirm" required autoComplete="off" pattern={board.uuid} />
        </label>
        <button disabled={busy} type="submit">
          {busy ? "Saving…" : scope === "host" ? "Tighten rig policy" : "Tighten GPU policy"}
        </button>
        <output>{message}</output>
      </form>
    </details>
  );
}

export function ThermalView({ data, reload }: { data: ThermalData; reload: () => void }) {
  const [host, setHost] = useState("");
  const [selection, setSelection] = useState("");
  const [holds, setHolds] = useState(false);
  const [query, setQuery] = useState("");
  const boards = data.boards;
  const held = boards.filter((b) => !b.thermal || b.thermal.blocked).length;
  const regulated = boards.filter((b) => b.thermal && !b.thermal.blocked && b.thermal.requested < b.thermal.baseline).length;
  const shown = boards.filter(
    (b) =>
      (!host || b.host_id === host) &&
      (!holds || !b.thermal || b.thermal.blocked) &&
      (b.uuid + " " + b.model + " " + b.host_id).toLowerCase().includes(query.trim().toLowerCase()),
  );
  const active = shown.find((b) => b.uuid === selection) || shown[0];
  const t = active?.thermal,
    points = t?.history || [];
  return (
    <section className="card wide-card thermal" aria-label="Fleet thermal management">
      <header>
        <div>
          <h2>
            <Thermometer size={19} /> Thermal management
          </h2>
          <p>
            {boards.length} GPUs · {regulated} safely below baseline · {held} on thermal hold
          </p>
        </div>
        <div className="thermal-filter">
          <select aria-label="Filter by rig" value={host} onChange={(e) => setHost(e.target.value)}>
            <option value="">All rigs</option>
            {[...new Set(boards.map((b) => b.host_id))].sort().map((h) => (
              <option key={h}>{h}</option>
            ))}
          </select>
          <input
            type="search"
            aria-label="Search model or UUID"
            placeholder="Find GPU"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button type="button" aria-pressed={holds} onClick={() => setHolds(!holds)}>
            On hold {held}
          </button>
        </div>
      </header>
      <div className="thermal-list" tabIndex={0} role="region" aria-label="GPU thermal readings">
        <table>
          <thead>
            <tr>
              {[
                "GPU / UUID",
                "Workload",
                "Core / memory",
                "Headroom",
                "Draw",
                "Limit / baseline",
                "Reduction",
                "Thermal state",
              ].map((h) => (
                <th key={h}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {shown.map((b) => {
              const r = b.thermal,
                status = r?.blocked && ["protecting", "recovering", "healthy"].includes(r.status)
                  ? "checking" : r?.status || "unavailable";
              const cut = r?.baseline && r.enforced != null ? (1 - r.enforced / r.baseline) * 100 : null;
              return (
                <tr
                  key={b.uuid}
                  data-selected={active.uuid === b.uuid}
                  onClick={(e) => {
                    setSelection(b.uuid);
                    const el = e.currentTarget,
                      frame = el.closest(".thermal-list");
                    if (frame && window.innerWidth <= 720)
                      frame.scrollTop += el.getBoundingClientRect().top - frame.getBoundingClientRect().top;
                  }}
                >
                  <td>
                    <button
                      type="button"
                      title={b.uuid}
                      aria-pressed={active.uuid === b.uuid}
                      onClick={() => setSelection(b.uuid)}
                    >
                      {b.host_id} · {model(b.model)}
                      <small>
                        {b.uuid.slice(0, 12)}…{b.uuid.slice(-4)}
                      </small>
                    </button>
                  </td>
                  <td>{label(r?.role)}</td>
                  <td>
                    {fmt(r?.core, "°C")} / {fmt(r?.memory, "°C")}
                  </td>
                  <td>{fmt(r?.margin, "°C")}</td>
                  <td>{fmt(r?.draw, " W")}</td>
                  <td>
                    {fmt(r?.enforced)} / {fmt(r?.baseline, " W")}
                  </td>
                  <td>{cut == null ? "—" : cut.toFixed(1) + "%"}</td>
                  <td>
                    <span className={"temp-" + status}>{states[status] || status}</span>
                    <small>{b.operator_quarantine ? "Operator quarantine"
                      : !r || r.blocked ? "Unavailable for allocation"
                      : b.instance_id ? "Allocated"
                      : !b.commercial_qualified ? "Other scheduler hold"
                      : "Thermally eligible"}</small>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {!shown.length && <p>No GPU matches this filter.</p>}
      </div>
      {active && (
        <article>
          <div className="thermal-heading">
            <div>
              <strong>
                {active.host_id} · {model(active.model)}
              </strong>
              <code>{active.uuid}</code>
            </div>
            <span>{t?.reason || (t ? "Within operating limits" : "Telemetry unavailable")}</span>
          </div>
          {t?.cooling_advisory && <p>Repeated thermal events. Check airflow, fans and cooling contact.</p>}
          <div className="thermal-facts">
            {t?.blocked && t.status === "protecting" && t.admission_seconds != null &&
              <span>Safe readings <b>{t.admission_seconds} / 300 s</b></span>}
            <span>
              Last reading <b>{t?.sample_at ? clock(t.sample_at) : "—"}</b>
            </span>
            <span>
              Fan target <b>{fmt(t?.fan, "%")}</b>
            </span>
            <span>
              Core clock <b>{fmt(t?.graphics_mhz, " MHz")}</b>
            </span>
            <span>
              Memory clock <b>{fmt(t?.memory_mhz, " MHz")}</b>
            </span>
            <span>
              Cooling{" "}
              <b>
                {t?.isolate || t?.status === "inspection"
                  ? "Inspection required"
                  : t?.baseline && t.requested < t.baseline
                    ? t.cool_seconds >= 300
                      ? "Recovery checks active"
                      : fmt(t.cool_seconds, " / 300 s")
                    : "No reduction"}
              </b>
            </span>
            <span>
              Slowdown{" "}
              <b>
                {t?.hw
                  ? "Hardware"
                  : t?.sw
                    ? "Software"
                    : t?.hw === false && t.sw === false
                      ? "Inactive"
                      : "—"}
              </b>
            </span>
            <span>
              Power brake <b>{t?.brake == null ? "—" : t.brake ? "Active" : "Inactive"}</b>
            </span>
            {t?.limits && (
              <span>
                Target{" "}
                <b>
                  {t.limits.recover}–{t.limits.target}°C
                </b>
              </span>
            )}
            {active.instance_id && (
              <span>
                Instance <b>{active.instance_id}</b>
              </span>
            )}
          </div>
          <div className="thermal-trends">
            <Trend points={points} field={1} title="Core temperature" unit="°C" />
            <Trend points={points} field={2} title="Board power" unit=" W" />
          </div>
          {t?.events?.length ? (
            <details className="thermal-events">
              <summary>
                Last event · {clock(t.events[t.events.length - 1].at)} ·{" "}
                {t.events[t.events.length - 1].reason}
              </summary>
              {[...t.events].reverse().map((e) => (
                <div key={e.at}>
                  {new Date(e.at * 1000).toLocaleString()} · {label(e.role)} · {e.reason} ·{" "}
                  {fmt(e.core, "°C")} · {fmt(e.margin, "°C margin")} · {fmt(e.draw, " W")} · Limit{" "}
                  {fmt(e.cap, " W")}
                </div>
              ))}
            </details>
          ) : (
            <p>No recorded thermal events for this GPU.</p>
          )}
          {t?.limits && t.status !== "unavailable" && (
            <Thresholds board={active} limits={t.limits} key={active.uuid} reload={reload} />
          )}
        </article>
      )}
      <footer>
        Read at {clock(data.at)} · Unreported sensors show a dash. Fan percentages show driver targets.
      </footer>
    </section>
  );
}

export function ThermalPanel() {
  const feed = useApi<ThermalData>("/api/v1/admin/thermal");
  useEffect(() => {
    const timer = setInterval(() => {
      if (!document.hidden && !feed.loading) feed.reload();
    }, 5000);
    return () => clearInterval(timer);
  }, [feed.reload, feed.loading]);
  return feed.data ? (
    <ThermalView data={feed.data} reload={feed.reload} />
  ) : (
    <div role="status" className="wide-card">
      {feed.error ? "Thermal data unavailable. Retrying…" : "Reading thermal sensors…"}
    </div>
  );
}
