import { useEffect, useState } from "react";
import { ArrowRight, ArrowUpRight, Copy, Play, Headphones } from "lucide-react";
import { Link } from "../router";
import { useApi } from "../hooks";
import { accessPath } from "./interest";
import { formatUsd } from "../api";
import { Screening } from "./Media";

export type Project = Record<string,string>;
// Keep source, processing and delivery distinct for every reviewed project.
// Unknown formats retain the owner's text, including any scope or currency qualifier.
const labels: Record<string,string> = {
  models:"Models", hardware:"Hardware", native:"Native generation", settings:"Generation settings",
  generation:"Generation time", export:"Delivered media", duration:"Exact duration",
  rental:"Total READY time", cost:"Recorded cost", prompt:"Published prompt",
  provenance:"Source", published:"Published",
};
function duration(text: string) {
  const match = /^(\d+(?:\.\d+)?) seconds?$/.exec(text);
  if (!match) return text;
  const seconds = Math.round(Number(match[1]));
  return [Math.floor(seconds / 60), seconds % 60].map(n=>String(n).padStart(2,"0")).join(":");
}
function measuredCost(text: string) {
  const match = /^\$(\d+(?:\.\d+)?) rental equivalent$/.exec(text);
  return match && Number(match[1]) >= .01 ? "≈ " + formatUsd(Number(match[1])) : text;
}
const productNames: Record<string,string> = {
  "/apps/video":"Creator Studio", "/apps/image":"image generation", "/apps/audio":"audio tools",
  "/apps/development":"AI development", "/apps/llm":"LLM inference", "/apps/training":"fine-tuning", "/gpus":"GPU Cloud",
};
export function ProjectView({p,preview=false}:{p:Project;preview?:boolean}) {
  const [copied,copy]=useState("");
  const url = "https://coresome.eu/showcase/"+p.slug;
  return <div className="project-view">
    <div className="project-media">
      {p.kind === "video" ? <video preload="none" muted playsInline controls poster={p.poster} aria-label={p.title}>
        {["ridge","coast","reel","workflow"].includes(p.media) && <source type="video/webm" src={`/home/${p.media}.webm`}/>}
        <source type="video/mp4" src={p.src}/>
        {["ridge","reel"].includes(p.media) && <track kind="captions" src={`/home/${p.media}.vtt`} label="English" srcLang="en"/>}
      </video> : <img alt={p.alt} src={p.poster}/>}
      {p.kind==="audio" && <><audio preload="none" controls src={p.src} aria-label={p.title}/><p>Instrumental score with synthesized wind. No speech.</p></>}
    </div>
    <div><p className="home-overline">{p.category}</p>
      {preview ? <h2>{p.title}</h2> : <h1>{p.title}</h1>}<p>{p.description}</p>
      {p.cost && <div className="project-cost">
        <strong>{measuredCost(p.cost)}</strong> in measured compute rental cost
        <p>Internal qualification credit covered this demonstration. There was no customer payment. Actual costs vary.</p>
      </div>}
      {!preview && <div className="home-actions">
        <Link to={p.product} className="home-button">Explore {productNames[p.product] ?? "the application"} <ArrowRight/></Link>
        <Link to={accessPath(p.product)} className="home-link">Request Early Access</Link>
      </div>}
      <dl>{Object.entries(labels).map(([key,label])=>p[key] && <div key={key}><dt>{label}</dt><dd>{p[key]}</dd></div>)}</dl>
      {!preview && <>
        <div className="home-actions"><a className="home-link" target="_blank" rel="noopener noreferrer" href={"https://www.linkedin.com/sharing/share-offsite/?url="+encodeURIComponent(url)}>Share on LinkedIn <ArrowUpRight/></a>
        <button className="home-link" onClick={async()=>{try {await navigator.clipboard.writeText(url);copy("Link copied");}catch{copy(url);}}}><Copy size={16}/>Copy link</button></div>
        <div role="status">{copied}</div></>}
    </div>
  </div>;
}

export default function Gallery({slug}:{slug:string}) {
  const [category, select] = useState("All");
  const [playing, play] = useState(false);
  const request = useApi<Project | {projects:Project[]}>("/api/v1/public/showcase"+(slug?"/"+encodeURIComponent(slug):""));
  const projects:Project[] = Array.isArray(request.data?.projects) ? request.data.projects : [];
  const visible = projects.filter(p=>category==="All"||category===p.category);
  const filter = ["All", ...new Set(projects.map(p=>p.category))];
  useEffect(()=>{
    if (slug && request.data && "title" in request.data) document.title = "Coresome — "+request.data.title;
  }, [slug,request.data]);
  return <main className="home"><div className="home-width home-section gallery">
    {slug ? <Link to="/showcase" className="home-link">← All projects</Link> :
      <><div className="home-heading"><div><p className="home-overline">Showcase</p><h1>Made on Coresome.</h1></div>
        <button className="home-link reel-control" onClick={()=>play(true)}><Play size={18}/>Watch the showreel</button></div>
        <p>See the results, then explore the models, hardware and measured work behind them.</p></>}
    {request.loading ? <p role="status">Loading projects…</p> : request.error || !request.data ?
      <p role="alert">This project or collection is unavailable. <button className="home-link" onClick={request.reload}>Retry</button></p> :
      slug ? <ProjectView p={request.data as Project}/> :
        <><div className="demo-controls" role="group" aria-label="Filter projects">{filter.map(c=>
          <button key={c} aria-pressed={category===c} onClick={()=>select(c)}>{c}
            <span aria-hidden="true">{c==="All" ? projects.length : projects.filter(p=>p.category===c).length}</span></button>)}</div>
          <span className="sr-only" role="status">{visible.length} {category==="All" ? "" : category} projects</span>
          <div className="gallery-grid">{visible.map((p,i)=>
            <Link key={p.slug} to={"/showcase/"+p.slug}>
              <div><img src={p.poster} alt={p.alt} loading={i<2?"eager":"lazy"} decoding="async"
                srcSet={p.poster==="/home/ridge-1120.webp" ? "/home/ridge-640.webp 640w, /home/ridge-1120.webp 1120w" : undefined}
                sizes="(max-width:700px) 94vw, 46vw"/>
                {p.kind==="video" && <Play aria-hidden="true"/>}{p.kind==="audio" && <Headphones aria-hidden="true"/>}</div>
              <small>{p.category} {p.duration && <span title={p.duration}> · {duration(p.duration)}</span>}</small><h2>{p.title}<ArrowUpRight/></h2>
              <p>{p.hardware}{p.generation && !p.cost && " · "+p.generation+" generation"}</p>
              {p.cost && <p className="gallery-cost">{measuredCost(p.cost)} compute rental equivalent · internal credit</p>}
            </Link>)}</div>
          {!projects.length && <p>There are no published projects yet.</p>}</>}
    {playing && <Screening clip="reel" onClose={()=>play(false)}/>}
  </div></main>;
}
