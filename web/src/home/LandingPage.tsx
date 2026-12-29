import { useState } from "react";
import {
  ArrowRight, ArrowUpRight, AudioLines, BrainCircuit, Clapperboard,
  Code2, GraduationCap, SlidersHorizontal,
} from "lucide-react";
import { formatUsd } from "../api";
import { useApi } from "../hooks";
import { Link } from "../router";
import type { ModelCatalogResponse } from "../types";
import { Infrastructure, models } from "./Infrastructure";
import { type Clip, PlayIcon, Poster, Screening } from "./Media";

type Play = { play: (clip: Clip) => void };

function Hero({ play }: Play) {
  return (
    <section className="home-hero" aria-labelledby="home-title">
      <img className="hero-still" alt="" fetchPriority="high" width="1920" height="1080"
        src="/home/ridge-1120.webp" sizes="(max-width: 760px) 100vw, 82vw"
        srcSet="/home/ridge-640.webp 640w, /home/ridge-1120.webp 1120w, /home/ridge-1920.webp 1920w" />
      <div className="home-width">
        <div className="hero-copy">
          <p className="home-overline">European GPU cloud</p>
          <h1 id="home-title">Your ideas.<br />Our infrastructure<span>.</span></h1>
          <p>Make films, train models and run inference on dedicated NVIDIA GPUs we own and operate in Romania.</p>
          <div className="home-actions">
            <Link to="/apps" className="home-button">Explore AI apps <ArrowRight /></Link>
            <Link to="/gpus" className="home-button secondary">Explore GPU Cloud <ArrowUpRight /></Link>
          </div>
        </div>
        <button className="hero-watch" onClick={() => play("ridge")} aria-label="Watch Light over the Ridge">
          <PlayIcon />
          <span><strong>Light over the Ridge</strong><small>Made in Creator Studio<span>00:18</span></small></span>
        </button>
      </div>
    </section>
  );
}

function StudioRates() {
  const { data, loading } = useApi<ModelCatalogResponse>("/api/v1/public/models?view=studio");
  // As in the deployment picker, exclude standalone jobs and unqualified configurations.
  // Temporary occupancy and anonymous launch privileges do not set a tier's starting rate.
  const packages = data?.models?.filter(m => m.template_id === "comfyui-video" && m.compatibility_status !== "not_qualified")
    .flatMap(m => m.configurations).filter(c => c.configuration_id && c.creative_workspace?.studio_package
      && Number.isFinite(c.hourly_usd) && c.hourly_usd > 0) ?? [];
  return <div className="studio-options">
    {(["Essential", "Pro"] as const).map(tier => {
      const rates = packages.filter(c => c.creative_workspace?.tier === tier).map(c => c.hourly_usd);
      return <Link key={tier} to="/apps/video" className="studio-option">
        <h3>{tier} <ArrowUpRight size={18}/></h3>
        <p>{tier === "Essential" ? "One GPU for short clips and image animation." : "Multiple GPUs for larger video models and shot continuation."}</p>
        <span>{rates.length ? <>From <strong>{formatUsd(Math.min(...rates))}</strong> / hour</> : loading ? "Checking rates…" : "Check Studio pricing"}</span>
      </Link>;
    })}
  </div>;
}

function Studio({ play }: Play) {
  return (
    <section className="home-studio" aria-labelledby="studio-title">
      <div className="home-width home-section">
        <div className="studio-intro">
          <div>
            <p className="home-overline">Creator Studio</p>
            <h2 id="studio-title">From idea to finished film.</h2>
            <div className="studio-features">
              <p><Clapperboard />Generate video from text or an image. Continue a shot from its last frame and switch models in a compatible workspace.</p>
              <p><AudioLines />Compose an original AI score, synthesize environmental sounds and add narration in five languages.</p>
              <p><SlidersHorizontal />Trim and split clips, add transitions and captions, then mix audio and video on a multitrack timeline and export an MP4.</p>
            </div>
            <Link to="/apps/video" className="home-link">Explore Creator Studio <ArrowRight /></Link>
          </div>
          <button className="studio-preview" onClick={() => play("workflow")}>
            <Poster name="studio" alt="The mountain sequence and music track in the Creator Studio timeline" />
            <span><PlayIcon />Watch the editing workflow <small>00:24</small></span>
          </button>
        </div>
        <StudioRates />
        <p className="home-note">Both tiers include the full editor. Studio requires approval during Founding Beta. Your signed quote confirms hardware and price. <Link to="/docs/creator-studio-projects">Studio guide</Link></p>
      </div>
    </section>
  );
}

function Films({ play }: Play) {
  return (
    <section className="home-films home-width home-section" aria-labelledby="films-title">
      <p className="home-overline">Screening room</p>
      <h2 id="films-title">Made on Coresome.</h2>
      <div className="film-grid">
        <article>
          <button aria-label="Play Light over the Ridge" onClick={() => play("ridge")}>
            <Poster name="ridge" alt="A snow ridge lit by the rising sun above a sea of clouds" />
            <PlayIcon /><small>00:18</small>
          </button>
          <h3>Light over the Ridge</h3>
          <p>One text prompt set the scene. Five shots, each guided by the previous shot’s last frame, carried the camera over the ridge. An original AI score plays over synthesized wind.</p>
          <details>
            <summary>How we made it</summary>
            <p>Four RTX 4090s ran Wan 2.2 at 832 × 480. The 832 × 468 picture was upscaled for the 18.25-second 1080p export. This preview is 720p.</p>
            <p>Generation, editing and review took 42.6 minutes of rental time, about $0.99 in measured rental-equivalent cost for this film. Other projects will vary.</p>
          </details>
        </article>
        <article>
          <button aria-label="Play the First Light coastline study" onClick={() => play("coast")}>
            <Poster name="coast" alt="Sunrise over turquoise water and a palm-lined beach" />
            <PlayIcon /><small>00:06</small>
          </button>
          <h3>First Light</h3>
          <p>The camera glides along the beach as the sun catches the palms. This silent 6.38-second study comes from a single Wan 2.2 text-to-video take.</p>
          <Link className="home-link" to="/docs/compute-benchmarks">View generation benchmarks <ArrowRight /></Link>
        </article>
      </div>
    </section>
  );
}

const tools = [
  { title: "LLM Inference", path: "llm", icon: BrainCircuit, copy: "Chat in Playground or serve a model with vLLM." },
  { title: "AI Fine-Tuning", path: "training", icon: GraduationCap, copy: "Train LoRA and QLoRA adapters on your own dataset." },
  { title: "Audio & Transcription", path: "audio", icon: AudioLines, copy: "Turn recorded speech into text for transcripts and subtitles." },
  { title: "AI Development", path: "development", icon: Code2, copy: "Prototype with Python, PyTorch and CUDA in a notebook or terminal." },
];

function Applications() {
  return (
    <section className="home-apps" aria-labelledby="apps-title">
      <div className="home-width home-section">
        <div className="home-heading">
          <div><p className="home-overline">AI applications</p><h2 id="apps-title">What will you build?</h2></div>
          <Link className="home-link" to="/apps">All AI apps <ArrowRight /></Link>
        </div>
        <div className="apps-examples">
          <Link to="/apps/image">
            <Poster name="observatory" alt="FLUX.2 Klein 4B output of a glass observatory in the Alps" />
            <div><small>FLUX.2 Klein 4B</small><h3>Image Generation <ArrowUpRight /></h3>
              <p>Turn a prompt into a still or refine an existing image.</p></div>
          </Link>
          <Link to="/apps/video">
            <Poster name="tram" alt="Wan 2.2 frame of a tram reflected on wet cobblestones" />
            <div><small>Wan 2.2 TI2V 5B</small><h3>Video Generation <ArrowUpRight /></h3>
              <p>Animate a reference image or direct a new scene.</p></div>
          </Link>
        </div>
        <div className="home-tools">
          {tools.map(({ title, path, icon: Icon, copy }) =>
            <Link key={path} to={`/apps/${path}`}><Icon /><div><h3>{title}</h3><p>{copy}</p></div><ArrowUpRight /></Link>)}
        </div>
      </div>
    </section>
  );
}

function Cloud() {
  const { data, loading } = useApi<{ models: { model: string; gpu_hour_usd: number }[] }>("/api/v1/public/pricing");
  return (
    <section className="home-width home-section home-cloud" aria-labelledby="cloud-title">
      <div>
        <p className="home-overline">GPU Cloud</p>
        <h2 id="cloud-title">Dedicated GPUs for your own stack.</h2>
        <p>Run Python and CUDA on one GPU or several. Work in your browser or connect over SSH. Fine-tune a model, then test it through a supported inference API.</p>
        <p>Keep files in your encrypted workspace across stops and starts, subject to your <Link to="/storage-retention-policy">retention terms</Link>.</p>
        <div className="home-actions">
          <Link to="/gpus" className="home-button">Configure GPUs <ArrowRight /></Link>
          <Link to="/docs/compute-benchmarks" className="home-link">Benchmarks <ArrowUpRight /></Link>
        </div>
      </div>
      <div className="home-rates">
        <div><span>NVIDIA GeForce</span><span>USD / GPU-hour</span></div>
        {models.map(model => {
          const rate = data?.models?.find(row => row.model === "NVIDIA GeForce " + model)?.gpu_hour_usd;
          return <div key={model}><strong>{model}</strong>
            <span>{rate && Number.isFinite(rate) && rate > 0 ? formatUsd(rate) : loading ? "…" : "Check pricing"}</span></div>;
        })}
        <Link className="home-link" to="/pricing">See pricing and included resources <ArrowRight /></Link>
      </div>
    </section>
  );
}

export function LandingPage() {
  const [clip, setClip] = useState<Clip | null>(null);
  return (
    <main className="home" itemScope itemType="https://schema.org/WebSite">
      <meta itemProp="name" content="Coresome" />
      <link itemProp="url" href="https://coresome.eu/" />
      <Hero play={setClip} />
      <Infrastructure />
      <Studio play={setClip} />
      <Films play={setClip} />
      <Applications />
      <Cloud />
      <section className="home-final" aria-labelledby="beta-title">
        <div className="home-width">
          <p className="home-overline">Founding Beta</p>
          <h2 id="beta-title">Bring your first project.</h2>
          <p>Explore the apps and hardware now. You’ll need an invitation and a verified email to launch a workspace.</p>
          <div className="home-actions">
            <Link className="home-button" to="/register">Use invitation <ArrowRight /></Link>
            <Link className="home-link" to="/docs/quickstart">Read the quickstart <ArrowUpRight /></Link>
          </div>
        </div>
      </section>
      {clip && <Screening clip={clip} onClose={() => setClip(null)} />}
    </main>
  );
}
