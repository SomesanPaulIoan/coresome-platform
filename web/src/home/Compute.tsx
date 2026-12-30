import { useState } from "react";
import { ArrowRight, ArrowUpRight, Braces, Clapperboard, Terminal, ChartNoAxesCombined, BookOpen, Server } from "lucide-react";
import { Link } from "../router";
import { formatUsd } from "../api";
import { useApi } from "../hooks";
import type { ModelCatalogResponse } from "../types";
import { examples } from "./configurations";
import { Benchmarks } from "./Benchmarks";
import { fleet, models } from "./Infrastructure";

export function useRates() {
  const { data, loading } = useApi<{ models: { model: string; gpu_hour_usd: number }[] }>("/api/v1/public/pricing");
  const rates = models.map(model => {
    const rate = data?.models?.find(row => row.model === "NVIDIA GeForce " + model)?.gpu_hour_usd;
    const gpu = fleet.nodes.flatMap(node => node.gpus).find(g => g.model === model)!;
    return { model, memory: gpu.vramGiB, price: rate && Number.isFinite(rate) && rate > 0 ? rate : null };
  }).sort((a,b) => (a.price ?? Infinity) - (b.price ?? Infinity));
  const studio = useApi<ModelCatalogResponse>("/api/v1/public/models?view=studio");
  const packages = studio.data?.models?.filter(m => m.template_id === "comfyui-video"
    && m.qualification_state === "qualified" && m.compatibility_status !== "not_qualified")
    .flatMap(m => m.configurations.filter(c => c.configuration_id && c.creative_workspace?.studio_package
      && Number.isFinite(c.hourly_usd) && c.hourly_usd > 0).map(config => ({ modelId: m.id, config }))) ?? [];
  return { rates, loading, packages, studioLoading: studio.loading };
}
export type Rates = ReturnType<typeof useRates>;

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
    copy:"In a supported PyTorch environment, open the browser terminal or use SSH with a registered key after the instance is READY. Check the GPU count and memory before launching a job.",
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
    result:"Standard Stop releases GPU compute after confirmed shutdown. Current packages retain the included workspace at no ongoing charge, subject to the retention policy. Earlier quotes keep their accepted terms.", link:"/docs/instance-lifecycle", action:"Read lifecycle terms" },
];
export function DeveloperTour({ full }: { full: boolean }) {
  const Heading = full ? "h2" : "h3";
  const [index, select] = useState(0);
  const demo = demos[index];
  return <section className="developer-tour" aria-label="Developer examples">
    <div className="demo-controls" role="group" aria-label="Select a developer example">{demos.map(({title,icon:Icon},i)=>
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
function MultiGpu({ rates, packages, studioLoading }: Rates) {
  return <section className="multi-examples" aria-label="Representative multi-GPU configurations">
    {examples.map(({key, model, count}) => {
      const rate = rates.find(row => row.model === model);
      if (!rate) return null;
      // Use the backend total and resources from the very same qualified configuration.
      // A nominal board size is distinct from the driver's usable-memory reading.
      const matches = packages.filter(({modelId, config: c}) =>
        modelId === "comfyui-video-wan22-t2v-a14b-fp8" && c.creative_workspace?.tier === "Pro"
        && c.gpu_model === "NVIDIA GeForce " + model && c.gpu_count === count);
      const config = matches.length === 1 ? matches[0].config : undefined;
      return <div key={key}>
        <strong>{count} × {model}</strong>
        <b>{config ? <>{formatUsd(config.hourly_usd)}<small> / hour total</small></> : studioLoading ? "…" : <Link to="/pricing">Check pricing</Link>}</b>
        <span>{rate.memory} GiB per GPU · {count * rate.memory} GiB distributed VRAM</span>
        {config && [config.included_vcpus, config.included_memory_gib, config.included_storage_gib].every(n=>Number.isFinite(n) && n>0) &&
          <span>{config.included_vcpus} vCPU · {config.included_memory_gib} GiB RAM · {config.included_storage_gib} GiB SSD</span>}
        <Link className="home-link" to={"/gpus?setup="+key}>View {model} options <ArrowUpRight/></Link>
      </div>;
    })}
    <div className="multi-scope"><strong>Multi-GPU examples</strong>
      <p>These configurations qualified for <Link to="/apps/video">Wan 2.2 A14B in Studio Pro</Link>. Each GPU has separate memory. Software must split the workload across devices. Other runtimes have their own limits.</p>
      <Link className="home-link" to="/docs/compute-benchmarks">Compare measured runs <ArrowRight/></Link>
    </div>
  </section>;
}

export function Cloud({ full=false, ...pricing }: Rates & {full?:boolean}) {
  const { rates, loading } = pricing;
  const H = full ? "h1" : "h2";
  return <section id="gpu-cloud" tabIndex={-1} className="compute-section home-width home-section" aria-labelledby="compute-title">
    <div className="home-cloud">
      <div><p className="home-overline">GPU Cloud</p>
        <H id="compute-title">Dedicated NVIDIA GPUs by the hour.</H>
        <p>Build custom CUDA and PyTorch workflows in JupyterLab, over SSH or in the browser terminal. Run LLM inference with vLLM, connect through supported APIs or fine-tune models with LoRA and QLoRA.</p>
        <p>Compare supported setups on our servers in Romania. To launch a workspace, you need an invitation and a verified, approved account.</p>
        <div className="home-actions"><Link to="/gpus" className="home-button">Configure Your GPUs <ArrowRight/></Link>
          <Link to="/docs/compute-benchmarks" className="home-link">View Benchmarks <ArrowUpRight/></Link></div>
      </div>
      <section id="pricing" tabIndex={-1} className="home-rates" aria-label="GPU pricing">
        <div><span>NVIDIA GeForce</span><span>VRAM</span><span>USD / GPU-hour</span></div>
        {rates.map(({model,memory,price})=><div key={model}><strong>{model}</strong>
          <span>{memory} GiB</span><span>{price ? formatUsd(price) : loading ? "…" : "See pricing"}</span></div>)}
        <p>CPU, RAM and encrypted NVMe storage are included. Your signed quote confirms the exact resources and price.</p>
        <Link className="home-link" to="/pricing">Compare pricing <ArrowRight/></Link>
      </section>
    </div>
    <MultiGpu {...pricing}/>
    {full && <Benchmarks/>}
    <DeveloperTour full={full}/>
    {full && <nav className="quicksteps" aria-label="GPU quickstart">{steps.map(([name,url],i)=>
      <Link to={url} key={url}><span>0{i+1}</span>{name}<ArrowUpRight size={15}/></Link>)}</nav>}
    <p className="home-note">Your encrypted workspace persists across Stop and Start under the <Link to="/storage-retention-policy">retention policy</Link>. Current packages retain included storage at no charge while stopped. Earlier quotes keep their accepted terms. Availability is checked at configuration and restart.</p>
    {full && <div className="home-actions"><Link to="/early-access" className="home-button">Request access &amp; claim $10 <ArrowRight/></Link><Link to="/register" className="home-link">Use invitation</Link><Link to="/login" className="home-link">Sign in</Link></div>}
  </section>;
}

export function ComputePage() {
  const rates = useRates();
  return <main className="home"><Cloud {...rates} full/></main>;
}
