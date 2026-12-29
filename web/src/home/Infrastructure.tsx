import { CircuitBoard, Cpu, HardDrive, MemoryStick, Server } from "lucide-react";
import fleet from "./infrastructure.json";

export { fleet };
const { nodes } = fleet;
export const cores = nodes.reduce((sum,n) => sum+n.cores,0);
export const threads = nodes.reduce((sum,n) => sum+n.threads,0);
// Only add filename-matched, approved 3:2 derivatives after visual redaction review.
const equipment = import.meta.glob<string>("./equipment/node-*.webp", {eager:true, import:"default",query:"?url"});
function NodeArt({ number, count }: {number:number; count:number}) {
  const src = equipment["./equipment/node-" + String(number).padStart(2,"0") + ".webp"];
  return src ? <img className="node-boards node-photo" alt={"Compute Node "+number+" in Romania"} loading="lazy" src={src} width="900" height="600"/> : <Boards count={count}/>;
}
type Node = typeof nodes[number];
const distributed = (node: Node) => node.gpus.reduce((sum, gpu) => sum + gpu.vramGiB * gpu.count, 0);
const gpuCount = (node: Node) => node.gpus.reduce((sum, gpu) => sum + gpu.count, 0);
const total = (value: (node: Node) => number) => nodes.reduce((sum, node) => sum + value(node), 0);
const terabytes = (bytes: number) => (bytes / 1e12).toFixed(2);
export const models = Array.from(new Set(nodes.flatMap(node => node.gpus.map(gpu => gpu.model))));
const metrics = [
  { icon: Server, label: "Compute servers", number: nodes.length },
  { icon: CircuitBoard, label: "NVIDIA GPUs", number: total(gpuCount) },
  { icon: Cpu, label: "Distributed VRAM", number: total(distributed), unit: "GiB" },
  { icon: MemoryStick, label: "System RAM", number: total(node => node.ramGiB), unit: "GiB" },
  { icon: HardDrive, label: "NVMe SSD storage", number: terabytes(total(node => node.nvmeBytes)), unit: "TB" },
];

// One illustrated board per physical GPU. This is a count diagram, not a chassis or slot map.
function Boards({ count }: { count: number }) {
  return <svg viewBox="0 0 230 114" className="node-boards" aria-hidden="true" fill="none">
    <g transform={`translate(${(6 - count) * 9} 0)`}>
      {Array.from({ length: count }, (_, i) =>
        <g key={i} transform={`translate(${i * 18} ${i * 7})`}>
          <path d="M6 38 116 5 129 10 18 44Z" fill="var(--board-top)" stroke="var(--board-line)" />
          <path d="M6 38v30l12 6V44Z" fill="var(--board-edge)" stroke="var(--board-line)" />
          <path d="M18 44 129 10v30L18 74Z" fill="var(--board-face)" stroke="var(--board-line)" />
          <path d="M9 46v13m3-12v13m3-12v13" stroke="var(--board-line)" />
          <path d="M8 41l8 4" stroke="var(--accent)" strokeWidth="2" />
          {i === count - 1 && <g transform="translate(21 46) skewY(-17)">
            <path d="M0 0H105V24H0Z" fill="var(--board-edge)" />
            <path d="M30 2h45L67 22H38Z" stroke="var(--board-line)" />
            {[16, 53, 89].map(x => <g key={x} transform={`translate(${x} 12)`}>
              <circle r="10.5" stroke="var(--board-line)" fill="var(--board-face)" />
              {Array.from({ length: 9 }, (_, j) =>
                <path key={j} d="M0-2Q-4-7 0-9L3-8Q0-6 2-2Z" fill="var(--board-line)" transform={`rotate(${j * 40})`} />)}
              <circle r="2" fill="var(--accent)" />
            </g>)}
          </g>}
          <path d="M37 68v4l48-15v-4" fill="var(--accent)" />
        </g>)}
    </g>
  </svg>;
}

export function Infrastructure() {
  return (
    <section id="infrastructure" tabIndex={-1} aria-labelledby="hardware-title">
      <div className="capacity">
        <dl className="home-width" aria-label="Installed fleet capacity">
          {metrics.map(({ icon: Icon, label, number, unit }) =>
            <div key={label}>
              <dt><Icon aria-hidden="true" size={18} />{label}</dt>
              <dd>{number}{unit && <span> {unit}</span>}</dd>
            </div>)}
        </dl>
      </div>
      <div className="home-width home-section">
        <div className="home-heading">
          <div>
            <p className="home-overline">Infrastructure</p>
            <h2 id="hardware-title">Built on our own hardware.</h2>
          </div>
          <p>We own and operate these servers in {fleet.country}. Across the fleet, {cores} CPU cores provide {threads} threads. Each GPU has its own VRAM.</p>
        </div>
        <div className="node-grid">
          {nodes.map((node, i) => <article key={i}>
            <h3>Compute Node {String(i + 1).padStart(2, "0")}</h3>
            <NodeArt number={i+1} count={gpuCount(node)} />
            <div className="node-gpus">
              {node.gpus.map(gpu => <strong key={gpu.model}>{gpu.count} × {gpu.model}</strong>)}
            </div>
            <p>{node.gpus[0].vramGiB} GiB each · {distributed(node)} GiB total</p>
            <div className="node-specs">
              <strong>{node.cpu}</strong>
              <span>{node.cores} cores · {node.threads} threads</span>
              <span>{node.ramGiB} GiB RAM</span>
              <span>{terabytes(node.nvmeBytes)} TB NVMe SSD</span>
            </div>
            <p className="node-work"><span>Example workload</span>{node.workload}</p>
          </article>)}
        </div>
      </div>
    </section>
  );
}
