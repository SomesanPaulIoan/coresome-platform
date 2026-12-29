import { useState } from "react";
import { ArrowRight, ArrowUpRight, Braces, Clapperboard, Cpu, Terminal, ChartNoAxesCombined, BookOpen, Server } from "lucide-react";
import { Link } from "../router";
import { formatUsd } from "../api";
import { useApi } from "../hooks";
import { fleet, models } from "./Infrastructure";

export function useRates() {
  const { data, loading } = useApi<{ models: { model: string; gpu_hour_usd: number }[] }>("/api/v1/public/pricing");
  const rates = models.map(model => {
    const rate = data?.models?.find(row => row.model === "NVIDIA GeForce " + model)?.gpu_hour_usd;
    const gpu = fleet.nodes.flatMap(node => node.gpus).find(g => g.model === model)!;
    return { model, memory: gpu.vramGiB, price: rate && Number.isFinite(rate) && rate > 0 ? rate : null };
  }).sort((a,b) => (a.price ?? Infinity) - (b.price ?? Infinity));
  return { rates, loading };
}
type Rates = ReturnType<typeof useRates>;

export function Journeys() {
  return <section className="journeys" aria-label="Two ways to use Coresome"><div className="home-width">
    <article><Clapperboard /><h2>Create with AI.</h2><p>Turn ideas into images, films and original soundtracks. Direct each shot, add narration and edit in one creative workspace.</p>
      <Link to="/apps" className="home-link">Explore Creative Applications <ArrowRight/></Link></article>
    <article><Braces /><h2>Build with AI.</h2><p>Run inference, train adapters and develop AI applications on the same dedicated NVIDIA infrastructure. Choose a notebook, terminal or API.</p>
      <Link to="/gpu-cloud" className="home-link">Explore GPU Cloud <ArrowRight/></Link></article>
  </div></section>;
}

const demos = [
  { title:"PyTorch", icon: BookOpen, label:"JupyterLab · Python", heading:"Check CUDA in a notebook.",
    copy:"List the GPUs visible to your kernel, then multiply two matrices on the GPU. Keep the notebook in /workspace between sessions.",
    code:'import torch\n\nassert torch.cuda.is_available()\nfor i in range(torch.cuda.device_count()):\n    print(torch.cuda.get_device_name(i))\n\nx = torch.randn(1024, 1024, device="cuda")\nprint((x @ x.T).shape)',
    result:"In a separate PyTorch benchmark, a 64 MiB all-reduce on four RTX 4090s took 29.56 ms at the slowest rank’s median.", link:"/docs/jupyterlab", action:"Open JupyterLab guide" },
  { title:"Terminal", icon: Terminal, label:"Browser terminal · Shell", heading:"Inspect the selected GPUs.",
    copy:"Open Terminal in a READY instance or connect over SSH with a registered key. Check the GPU count and memory before launching a job.",
    code:'nvidia-smi --query-gpu=name,memory.total,memory.used \\\n  --format=csv\n\npython -c "import torch; print(torch.cuda.device_count())"\n\ndf -h /workspace',
    result:"For a four-GPU allocation, check that exactly four devices appear. VRAM belongs to each device separately.", link:"/docs/public-ssh", action:"Connect over SSH" },
  { title:"Inference", icon: Braces, label:"Managed API · Python", heading:"Stream the first response.",
    copy:"Select a qualified model. Try prompts in Playground on supported Ollama instances, or enable API Access on an eligible managed deployment. Use its base URL, key and model ID.",
    code:'from openai import OpenAI\nimport os\n\nclient = OpenAI(base_url=os.environ["CORESOME_BASE_URL"],\n                api_key=os.environ["CORESOME_API_KEY"])\nfor event in client.chat.completions.create(\n    model=os.environ["CORESOME_MODEL"], stream=True,\n    messages=[{"role":"user","content":"Explain CUDA."}]):\n    if event.choices:\n        print(event.choices[0].delta.content or "", end="")',
    result:"Qwen3 32B AWQ on two RTX 4080 SUPERs reached 15.647 tokens/s in a single-request vLLM benchmark.", link:"/apps/llm", action:"Explore LLM inference" },
  { title:"Training", icon: ChartNoAxesCombined, label:"Training Studio · Verified run", heading:"Train and evaluate an adapter.",
    copy:"Select a dataset and inspect its preview. Track training progress, save a checkpoint, then compare the adapter against the base model and export the weights.",
    code:"Qwen3 0.6B                     QLoRA\nRTX 4080 SUPER                 1 GPU\n\nValidated examples             32\nSaved checkpoint               step 2\nResumed training               step 100\nEvaluation                     completed\nAdapter download               verified",
    result:"LoRA on an RTX 5080 also completed the checkpoint, resume, evaluation and adapter export workflow.", link:"/docs/training-datasets", action:"Read the training guide" },
  { title:"Deployment", icon: Server, label:"Deployment · Workspace lifecycle", heading:"Watch usage as you work.",
    copy:"Review the signed configuration, launch and wait for READY. Use the instance page to inspect CPU, RAM, GPU memory and storage. Check sample timestamps before interpreting usage.",
    code:"Choose GPUs     →   Review included resources\nSelect image    →   Confirm the signed rate\nREADY           →   Open workspace and metrics\nStop            →   Keep the project on storage\nStart           →   Check compatible capacity",
    result:"Standard Stop releases GPU compute after confirmed shutdown. Retained storage is billed separately. Check your accepted terms before stopping.", link:"/docs/instance-lifecycle", action:"Read lifecycle terms" },
];
export function DeveloperTour({ full }: { full: boolean }) {
  const Heading = full ? "h2" : "h3";
  const [index, select] = useState(0);
  const demo = demos[index];
  return <section className="developer-tour" aria-label="Developer examples">
    <div className="demo-controls">{demos.map(({title,icon:Icon},i)=>
      <button key={title} aria-pressed={i===index} onClick={()=>select(i)}><Icon size={17}/>{title}</button>)}</div>
    <div className="developer-pane">
      <div aria-live="polite"><Heading>{demo.heading}</Heading><p>{demo.copy}</p>
        <Link className="home-link" to={demo.link}>{demo.action} <ArrowRight/></Link></div>
      <div className="developer-example"><div>{demo.label}<small>{index<3?"Code example":index===3?"Run summary":"Guide"}</small></div>
        <pre role="region" tabIndex={0} aria-label={demo.label}><code>{demo.code}</code></pre>
        <p>{demo.result}</p></div>
    </div>
  </section>;
}

const steps = [
  ["Choose your GPUs", "/gpus"], ["Launch a workspace", "/docs/first-instance"],
  ["Connect by browser or SSH", "/docs/browser-workspace"], ["Run your workload", "/docs/pytorch-cuda"],
  ["Stop when finished", "/docs/instance-lifecycle"]
];
export function Cloud({ rates, loading, full=false }: Rates & {full?:boolean}) {
  const H = full ? "h1" : "h2";
  return <section className="compute-section home-width home-section" aria-labelledby="compute-title">
    <div className="home-cloud">
      <div><p className="home-overline">GPU Cloud</p>
        <H id="compute-title">Dedicated GPU compute. Your stack. Your rules.</H>
        <p>Deploy dedicated NVIDIA GPUs for model training, LLM inference, CUDA development and custom AI workloads on infrastructure we own and operate in Europe.</p>
        <p>Choose one GPU or several. Run PyTorch in JupyterLab, serve models with vLLM or train LoRA and QLoRA adapters. Browser Terminal, SSH and inference APIs are available on supported configurations.</p>
        <div className="home-actions"><Link to="/gpus" className="home-button">Configure Your GPUs <ArrowRight/></Link>
          <Link to="/docs/compute-benchmarks" className="home-link">View Benchmarks <ArrowUpRight/></Link></div>
      </div>
      <div className="home-rates">
        <div><span>NVIDIA GeForce</span><span>VRAM</span><span>USD / GPU-hour</span></div>
        {rates.map(({model,memory,price})=><div key={model}><strong>{model}</strong>
          <span>{memory} GiB</span><span>{price ? formatUsd(price) : loading ? "…" : "See pricing"}</span></div>)}
        <p>Pay by the hour with no long-term commitment. CPU, RAM and NVMe storage are included according to your configuration. Your signed quote confirms the rate and included resources.</p>
        <Link className="home-link" to="/pricing">Compare pricing <ArrowRight/></Link>
      </div>
    </div>
    <div className="multi-examples">
      <div><Cpu/><strong>4 × RTX 4090</strong><span>4 × 24 GiB · 96 GiB distributed</span></div>
      <div><Cpu/><strong>5 × RTX 5080</strong><span>5 × 16 GiB · 80 GiB distributed</span></div>
      <p>Examples qualified for specific workloads. Each GPU has separate memory. Combining devices requires compatible software.</p>
    </div>
    <DeveloperTour full={full}/>
    <nav className="quicksteps" aria-label="GPU quickstart">{steps.map(([name,url],i)=>
      <Link to={url} key={url}><span>0{i+1}</span>{name}<ArrowUpRight size={15}/></Link>)}</nav>
    <p className="home-note">Your encrypted workspace persists across Stop and Start under the <Link to="/storage-retention-policy">retention policy</Link>. Stored data can incur charges while stopped. Availability is checked at configuration and restart.</p>
    {full && <div className="home-actions"><Link to="/early-access" className="home-button">Request Early Access <ArrowRight/></Link><Link to="/register" className="home-link">Use invitation</Link></div>}
  </section>;
}

export function ComputePage() {
  const rates = useRates();
  return <main className="home"><Cloud {...rates} full/></main>;
}
