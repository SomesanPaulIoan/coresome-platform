import { useEffect, useState } from "react";
import { ArrowRight, ArrowUpRight, Copy, Play, Headphones } from "lucide-react";
import { Link } from "../router";
import { useApi } from "../hooks";
import { Screening } from "./Media";

export type Project = Record<string,string>;
const labels:Record<string,string> = {models:"Models",hardware:"Hardware",native:"Native canvas",export:"Delivery",duration:"Duration",generation:"Generation time",rental:"Total READY time",cost:"Measured cost",settings:"Settings",prompt:"Published prompt",provenance:"Source",published:"Published"};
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
      <dl>{Object.entries(labels).map(([key,label])=>p[key] && <div key={key}><dt>{label}</dt><dd>{p[key]}</dd></div>)}</dl>
      {p.cost && <p className="home-note">Measured for this production using internal credit. Future rental costs will vary.</p>}
      {!preview && <><Link to={p.product} className="home-button">Explore the application <ArrowRight/></Link>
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
          <button key={c} aria-pressed={category===c} onClick={()=>select(c)}>{c}</button>)}</div>
          <div className="gallery-grid">{projects.filter(p=>category==="All"||category===p.category).map((p,i)=>
            <Link key={p.slug} to={"/showcase/"+p.slug}>
              <div><img src={p.poster} alt={p.alt} loading={i<2?"eager":"lazy"}/>
                {p.kind==="video" && <Play aria-hidden="true"/>}{p.kind==="audio" && <Headphones aria-hidden="true"/>}</div>
              <small>{p.category} {p.duration && " · "+p.duration}</small><h2>{p.title}<ArrowUpRight/></h2>
              <p>{p.hardware}{p.cost && " · "+p.cost}</p>
            </Link>)}</div>
          {!projects.length && <p>There are no published projects yet.</p>}</>}
    {playing && <Screening clip="reel" onClose={()=>play(false)}/>}
  </div></main>;
}
